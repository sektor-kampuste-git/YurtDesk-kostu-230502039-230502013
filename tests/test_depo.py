"""Depo testleri: aynı davranış hem SQLite hem Postgres için doğrulanır.

Postgres testleri yalnızca TEST_DATABASE_URL tanımlıysa çalışır (yerelde geçici bir sunucu veya Supabase).
"""

import os
import uuid

import pytest

from yurtdesk.depo import CakismaHatasi, Durum, PostgresDeposu, SqliteDeposu, depo_olustur
from yurtdesk.extract import CikarimSonucu
from yurtdesk.schema import Oncelik, Ticket


def ticket(**degisiklik) -> Ticket:
    veri = {
        "kategori": "tesisat",
        "oncelik": "normal",
        "konum": {"blok": "B", "kat": 3, "oda": "312"},
        "ozet": "Banyodaki musluk sabahtan beri akıyor.",
        "gerekce": "Su israfı var.",
    }
    veri.update(degisiklik)
    return Ticket.model_validate(veri)


def sonuc(t: Ticket | None = None) -> CikarimSonucu:
    return CikarimSonucu(
        ticket=t or ticket(),
        model="sahte-model",
        girdi_token=120,
        cikti_token=40,
        maliyet_usd=0.0000281,
        sure_sn=0.8,
        deneme_sayisi=1,
    )


@pytest.fixture(params=["sqlite", "postgres"])
def depo(request, tmp_path):
    if request.param == "sqlite":
        yield SqliteDeposu(tmp_path / "test.db")
        return
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL tanımlı değil")
    tablo = f"talepler_test_{uuid.uuid4().hex[:8]}"
    d = PostgresDeposu(url, tablo=tablo)
    yield d
    d._tabloyu_sil()


def test_ekle_ve_getir(depo):
    talep_id = depo.ekle("B blok 3. kat musluk akıyor", sonuc())
    k = depo.getir(talep_id)
    assert k is not None
    assert k.metin == "B blok 3. kat musluk akıyor"
    assert k.ticket == ticket()
    assert k.model_ticket == ticket()
    assert k.durum is Durum.BEKLEMEDE
    assert k.duzeltildi is False
    assert k.model == "sahte-model"
    assert k.girdi_token == 120 and k.cikti_token == 40
    assert k.maliyet_usd == pytest.approx(0.0000281)
    assert k.olusturma.tzinfo is not None


def test_olmayan_kayit_none(depo):
    assert depo.getir(999_999) is None


def test_gorevli_duzeltmesi_model_ciktisini_korur(depo):
    talep_id = depo.ekle("priz kıvılcım", sonuc())
    duzeltilmis = ticket(kategori="elektrik", oncelik="acil", gerekce="Kıvılcım yangın riski.")
    depo.guncelle(talep_id, ticket=duzeltilmis, durum=Durum.ONAYLANDI, gorevli_notu="elektrikçi çağrıldı")
    k = depo.getir(talep_id)
    assert k.ticket == duzeltilmis
    assert k.model_ticket == ticket()  # orijinal öneri değişmedi
    assert k.duzeltildi is True
    assert k.durum is Durum.ONAYLANDI
    assert k.gorevli_notu == "elektrikçi çağrıldı"
    assert k.guncelleme >= k.olusturma


def test_olmayan_kaydi_guncellemek_hata(depo):
    with pytest.raises(KeyError):
        depo.guncelle(424242, ticket=ticket(), durum=Durum.COZULDU)


def test_listeleme_acil_once_ve_filtre(depo):
    a = depo.ekle("lamba titriyor", sonuc(ticket(oncelik="düşük", kategori="elektrik")))
    b = depo.ekle("su baskını", sonuc(ticket(oncelik="acil", gerekce="Su baskını.")))
    c = depo.ekle("musluk akıyor", sonuc())
    depo.guncelle(c, ticket=ticket(), durum=Durum.COZULDU)

    hepsi = [k.id for k in depo.listele()]
    assert hepsi[0] == b  # acil en üstte
    assert set(hepsi) == {a, b, c}

    assert [k.id for k in depo.listele(durum=Durum.BEKLEMEDE)] == [b, a]
    assert [k.id for k in depo.listele(oncelik=Oncelik.DUSUK)] == [a]
    assert [k.id for k in depo.listele(kategori="elektrik")] == [a]


def test_istatistik(depo):
    depo.ekle("su baskını", sonuc(ticket(oncelik="acil", gerekce="Su baskını.")))
    x = depo.ekle("musluk", sonuc())
    depo.guncelle(x, ticket=ticket(kategori="temizlik"), durum=Durum.COZULDU)
    s = depo.istatistik()
    assert s.toplam == 2
    assert s.durumlara_gore[Durum.BEKLEMEDE] == 1
    assert s.durumlara_gore[Durum.COZULDU] == 1
    assert s.acik_acil == 1
    assert s.duzeltilen == 1
    assert s.toplam_maliyet_usd == pytest.approx(2 * 0.0000281)


def test_depo_olustur_varsayilan_sqlite(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("YURTDESK_SQLITE_YOLU", str(tmp_path / "x.db"))
    assert isinstance(depo_olustur(), SqliteDeposu)


def test_depo_olustur_postgres_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://k:s@localhost:1/db")
    d = depo_olustur(baglan=False)
    assert isinstance(d, PostgresDeposu)


def test_supabase_sql_dosyasi_kodla_senkron():
    import textwrap
    from pathlib import Path

    from yurtdesk.depo import ddl_postgres

    dosya = (Path(__file__).parent.parent / "sql" / "supabase_schema.sql").read_text(encoding="utf-8")
    beklenen = textwrap.dedent(ddl_postgres()).strip().replace("{t}", "talepler")
    assert beklenen in dosya, "sql/supabase_schema.sql eski; README'deki üretme komutunu çalıştırın"


def test_eski_surumle_guncelleme_reddedilir(depo):
    talep_id = depo.ekle("B blok 3. kat musluk akıyor", sonuc())
    gorulen = depo.getir(talep_id)
    depo.guncelle(talep_id, ticket=gorulen.ticket, durum=Durum.REDDEDILDI, gorevli_notu="mükerrer",
                  beklenen_guncelleme=gorulen.guncelleme)  # fmt: skip
    with pytest.raises(CakismaHatasi):
        depo.guncelle(talep_id, ticket=gorulen.ticket, durum=Durum.ONAYLANDI, beklenen_guncelleme=gorulen.guncelleme)
    k = depo.getir(talep_id)
    assert (k.durum, k.gorevli_notu) == (Durum.REDDEDILDI, "mükerrer")


def test_surumlu_guncelleme_kayit_yoksa_keyerror(depo):
    talep_id = depo.ekle("B blok 3. kat musluk akıyor", sonuc())
    k = depo.getir(talep_id)
    with pytest.raises(KeyError):
        depo.guncelle(talep_id + 999, ticket=k.ticket, durum=Durum.ONAYLANDI, beklenen_guncelleme=k.guncelleme)


def test_ayni_saat_adiminda_da_surum_ilerler(depo, monkeypatch):
    """Windows'ta saat çözünürlüğü kaba: iki yazma aynı ana düşse bile eski sürüm kabul edilmemeli."""
    import yurtdesk.depo as modul

    donmus = modul.datetime(2026, 12, 23, 12, 0, tzinfo=modul.UTC)

    class DonmusSaat(modul.datetime):
        @classmethod
        def now(cls, tz=None):
            return donmus

    monkeypatch.setattr(modul, "datetime", DonmusSaat)
    talep_id = depo.ekle("B blok 3. kat musluk akıyor", sonuc())
    gorulen = depo.getir(talep_id)
    depo.guncelle(talep_id, ticket=gorulen.ticket, durum=Durum.REDDEDILDI, beklenen_guncelleme=gorulen.guncelleme)
    with pytest.raises(CakismaHatasi):
        depo.guncelle(talep_id, ticket=gorulen.ticket, durum=Durum.ONAYLANDI, beklenen_guncelleme=gorulen.guncelleme)
