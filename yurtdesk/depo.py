"""Talep deposu: SQLite (yerel, sıfır kurulum) veya Postgres/Supabase (DATABASE_URL).

İki arka uç aynı SQL'i paylaşır; yalnızca parametre biçimi, zaman tipi ve DDL farklıdır.
Her işlem kendi bağlantısını açar: Streamlit'in çok iş parçacıklı yapısında paylaşılan bağlantı sorun çıkarır.

Görevli bir talebi düzelttiğinde modelin orijinal önerisi `model_ticket` sütununda saklı kalır;
böylece görevli düzeltmeleri sonradan eval verisi olarak kullanılabilir.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any

from .extract import CikarimSonucu
from .schema import Kategori, Oncelik, Ticket


class Durum(str, Enum):
    BEKLEMEDE = "beklemede"
    ONAYLANDI = "onaylandı"
    REDDEDILDI = "reddedildi"
    COZULDU = "çözüldü"


class CakismaHatasi(RuntimeError):
    """Kayıt, okunduğundan beri başka biri tarafından değiştirilmiş; güncelleme uygulanmadı."""


ACIK_DURUMLAR = (Durum.BEKLEMEDE, Durum.ONAYLANDI)


@dataclass
class TalepKaydi:
    id: int
    olusturma: datetime
    guncelleme: datetime
    metin: str
    ticket: Ticket
    model_ticket: Ticket
    durum: Durum
    gorevli_notu: str | None
    model: str
    girdi_token: int
    cikti_token: int
    maliyet_usd: float
    sure_sn: float

    @property
    def duzeltildi(self) -> bool:
        return self.ticket != self.model_ticket


@dataclass
class Istatistik:
    toplam: int = 0
    durumlara_gore: dict[Durum, int] = field(default_factory=lambda: {d: 0 for d in Durum})
    oncelige_gore_acik: dict[Oncelik, int] = field(default_factory=lambda: {o: 0 for o in Oncelik})
    kategoriye_gore: dict[Kategori, int] = field(default_factory=lambda: {k: 0 for k in Kategori})
    acik_acil: int = 0
    duzeltilen: int = 0
    toplam_maliyet_usd: float = 0.0


_SUTUNLAR = (
    "id, olusturma, guncelleme, metin, kategori, oncelik, blok, kat, oda, ozet, gerekce, "
    "model_ticket, durum, gorevli_notu, model, girdi_token, cikti_token, maliyet_usd, sure_sn"
)
_ONCELIK_SIRASI = "CASE oncelik WHEN 'acil' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END"
_TABLO_ADI = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")

_KATEGORILER = ", ".join(f"'{k.value}'" for k in Kategori)
_ONCELIKLER = ", ".join(f"'{o.value}'" for o in Oncelik)
_DURUMLAR = ", ".join(f"'{d.value}'" for d in Durum)


def _ticket_sutunlari(t: Ticket) -> tuple[Any, ...]:
    return (t.kategori.value, t.oncelik.value, t.konum.blok, t.konum.kat, t.konum.oda, t.ozet, t.gerekce)


def _tablo_adi_dogrula(tablo: str) -> str:
    # Tablo adı SQL'e biçimlendirilerek girer; yalnızca güvenli tanımlayıcılara izin ver.
    if not _TABLO_ADI.match(tablo):
        raise ValueError(f"geçersiz tablo adı: {tablo!r}")
    return tablo


class TalepDeposu(ABC):
    """Arka uçtan bağımsız depo arayüzü. SQL'ler '?' yer tutucusu ve '{t}' tablo adıyla yazılır."""

    tablo: str

    # --- arka uca özgü kısımlar ---
    @abstractmethod
    def _baglanti(self) -> Any:
        """Bağlam yöneticisi: başarıda commit, hatada rollback yapan bir bağlantı verir."""

    @abstractmethod
    def _ddl(self) -> str: ...

    def _sql(self, sorgu: str) -> str:
        return sorgu.replace("{t}", self.tablo)

    def _zaman_yaz(self, dt: datetime) -> Any:
        return dt

    def _zaman_oku(self, deger: Any) -> datetime:
        return deger

    # --- ortak kısımlar ---
    def _calistir(self, sorgu: str, parametreler: tuple = ()) -> list[tuple]:
        with self._baglanti() as b:
            imlec = b.cursor()
            try:
                imlec.execute(self._sql(sorgu), parametreler)
                return imlec.fetchall() if imlec.description else []
            finally:
                imlec.close()

    def semayi_kur(self) -> None:
        for ifade in self._ddl().split(";"):
            if ifade.strip():
                self._calistir(ifade)

    def ekle(self, metin: str, sonuc: CikarimSonucu) -> int:
        """Öğrencinin onayladığı model önerisini 'beklemede' olarak kaydeder, yeni id'yi döndürür."""
        simdi = self._zaman_yaz(datetime.now(UTC))
        t = sonuc.ticket
        satirlar = self._calistir(
            "INSERT INTO {t} (olusturma, guncelleme, metin, kategori, oncelik, blok, kat, oda, ozet, gerekce, "
            "model_ticket, durum, model, girdi_token, cikti_token, maliyet_usd, sure_sn) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                simdi,
                simdi,
                metin,
                *_ticket_sutunlari(t),
                t.model_dump_json(),
                Durum.BEKLEMEDE.value,
                sonuc.model,
                sonuc.girdi_token,
                sonuc.cikti_token,
                sonuc.maliyet_usd,
                sonuc.sure_sn,
            ),
        )
        return int(satirlar[0][0])

    def getir(self, talep_id: int) -> TalepKaydi | None:
        satirlar = self._calistir(f"SELECT {_SUTUNLAR} FROM {{t}} WHERE id = ?", (talep_id,))
        return self._kayda_cevir(satirlar[0]) if satirlar else None

    def listele(
        self,
        durum: Durum | None = None,
        oncelik: Oncelik | None = None,
        kategori: Kategori | str | None = None,
        limit: int | None = 500,
    ) -> list[TalepKaydi]:
        """Filtreye uyan talepleri acil olanlar önce, sonra en yeniler önce gelecek şekilde döndürür."""
        kosullar: list[str] = []
        parametreler: list[Any] = []
        if durum is not None:
            kosullar.append("durum = ?")
            parametreler.append(Durum(durum).value)
        if oncelik is not None:
            kosullar.append("oncelik = ?")
            parametreler.append(Oncelik(oncelik).value)
        if kategori is not None:
            kosullar.append("kategori = ?")
            parametreler.append(Kategori(kategori).value)
        where = f" WHERE {' AND '.join(kosullar)}" if kosullar else ""
        sinir = f" LIMIT {int(limit)}" if limit else ""
        satirlar = self._calistir(
            f"SELECT {_SUTUNLAR} FROM {{t}}{where} ORDER BY {_ONCELIK_SIRASI}, olusturma DESC, id DESC{sinir}",
            tuple(parametreler),
        )
        return [self._kayda_cevir(s) for s in satirlar]

    def guncelle(
        self,
        talep_id: int,
        *,
        ticket: Ticket,
        durum: Durum,
        gorevli_notu: str | None = None,
        beklenen_guncelleme: datetime | None = None,
    ) -> None:
        """Görevli kararını kaydeder. `model_ticket` değişmez. Kayıt yoksa KeyError.

        `beklenen_guncelleme` verilirse (okunan kaydın `guncelleme` değeri) kayıt o andan beri değiştiyse hiçbir şey
        yazılmaz ve CakismaHatasi yükselir. Kontrol UPDATE'in kendi koşuludur; eşzamanlı isteklerden biri kazanır.
        """
        simdi, surum = datetime.now(UTC), []
        if beklenen_guncelleme is not None:
            surum = [self._zaman_yaz(beklenen_guncelleme)]
            # Saat aynı adımda kalsa (ya da geri alınsa) bile her yazma sürümü ilerletir.
            simdi = max(simdi, beklenen_guncelleme + timedelta(microseconds=1))
        satirlar = self._calistir(
            "UPDATE {t} SET kategori = ?, oncelik = ?, blok = ?, kat = ?, oda = ?, ozet = ?, gerekce = ?, "
            "durum = ?, gorevli_notu = ?, guncelleme = ? WHERE id = ?"
            f"{' AND guncelleme = ?' if surum else ''} RETURNING id",
            (
                *_ticket_sutunlari(ticket),
                Durum(durum).value,
                (gorevli_notu or "").strip() or None,
                self._zaman_yaz(simdi),
                talep_id,
                *surum,
            ),
        )
        if not satirlar:
            if surum and self.getir(talep_id) is not None:
                raise CakismaHatasi(talep_id)
            raise KeyError(talep_id)

    def istatistik(self) -> Istatistik:
        s = Istatistik()
        for k in self.listele(limit=None):
            s.toplam += 1
            s.durumlara_gore[k.durum] += 1
            s.kategoriye_gore[k.ticket.kategori] += 1
            s.toplam_maliyet_usd += k.maliyet_usd
            s.duzeltilen += int(k.duzeltildi)
            if k.durum in ACIK_DURUMLAR:
                s.oncelige_gore_acik[k.ticket.oncelik] += 1
                s.acik_acil += int(k.ticket.oncelik is Oncelik.ACIL)
        return s

    def _kayda_cevir(self, s: tuple) -> TalepKaydi:
        (id_, olusturma, guncelleme, metin, kategori, oncelik, blok, kat, oda, ozet, gerekce,
         model_ticket, durum, notu, model, gt, ct, maliyet, sure) = s  # fmt: skip
        if isinstance(model_ticket, str):
            model_ticket = json.loads(model_ticket)
        return TalepKaydi(
            id=int(id_),
            olusturma=self._zaman_oku(olusturma),
            guncelleme=self._zaman_oku(guncelleme),
            metin=metin,
            ticket=Ticket.model_validate(
                {
                    "kategori": kategori,
                    "oncelik": oncelik,
                    "konum": {"blok": blok, "kat": kat, "oda": oda},
                    "ozet": ozet,
                    "gerekce": gerekce,
                }
            ),
            model_ticket=Ticket.model_validate(model_ticket),
            durum=Durum(durum),
            gorevli_notu=notu,
            model=model,
            girdi_token=int(gt),
            cikti_token=int(ct),
            maliyet_usd=float(maliyet),
            sure_sn=float(sure),
        )


class SqliteDeposu(TalepDeposu):
    def __init__(self, yol: str | Path, tablo: str = "talepler"):
        self.yol = Path(yol)
        self.tablo = _tablo_adi_dogrula(tablo)
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        self.semayi_kur()

    @contextmanager
    def _baglanti(self) -> Iterator[sqlite3.Connection]:
        b = sqlite3.connect(self.yol, timeout=10)
        try:
            with b:  # başarıda commit, hatada rollback
                yield b
        finally:
            b.close()

    def _ddl(self) -> str:
        return f"""
        CREATE TABLE IF NOT EXISTS {{t}} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            olusturma TEXT NOT NULL,
            guncelleme TEXT NOT NULL,
            metin TEXT NOT NULL,
            kategori TEXT NOT NULL CHECK (kategori IN ({_KATEGORILER})),
            oncelik TEXT NOT NULL CHECK (oncelik IN ({_ONCELIKLER})),
            blok TEXT, kat INTEGER, oda TEXT,
            ozet TEXT NOT NULL,
            gerekce TEXT,
            model_ticket TEXT NOT NULL,
            durum TEXT NOT NULL CHECK (durum IN ({_DURUMLAR})),
            gorevli_notu TEXT,
            model TEXT NOT NULL,
            girdi_token INTEGER NOT NULL DEFAULT 0,
            cikti_token INTEGER NOT NULL DEFAULT 0,
            maliyet_usd REAL NOT NULL DEFAULT 0,
            sure_sn REAL NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS {{t}}_durum_idx ON {{t}} (durum)
        """

    def _zaman_yaz(self, dt: datetime) -> str:
        return dt.isoformat()

    def _zaman_oku(self, deger: Any) -> datetime:
        return datetime.fromisoformat(deger)


def ddl_postgres() -> str:
    """Postgres/Supabase şeması. `sql/supabase_schema.sql` bu fonksiyondan üretilir."""
    return f"""
    CREATE TABLE IF NOT EXISTS {{t}} (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        olusturma TIMESTAMPTZ NOT NULL DEFAULT now(),
        guncelleme TIMESTAMPTZ NOT NULL DEFAULT now(),
        metin TEXT NOT NULL CHECK (char_length(metin) <= 1000),
        kategori TEXT NOT NULL CHECK (kategori IN ({_KATEGORILER})),
        oncelik TEXT NOT NULL CHECK (oncelik IN ({_ONCELIKLER})),
        blok TEXT, kat INTEGER, oda TEXT,
        ozet TEXT NOT NULL,
        gerekce TEXT,
        model_ticket JSONB NOT NULL,
        durum TEXT NOT NULL CHECK (durum IN ({_DURUMLAR})),
        gorevli_notu TEXT,
        model TEXT NOT NULL,
        girdi_token INTEGER NOT NULL DEFAULT 0,
        cikti_token INTEGER NOT NULL DEFAULT 0,
        maliyet_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
        sure_sn DOUBLE PRECISION NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS {{t}}_durum_idx ON {{t}} (durum);
    -- Supabase: RLS açık ve politika yok => anon/authenticated REST anahtarıyla tabloya erişilemez.
    -- Uygulama sunucu tarafında doğrudan Postgres bağlantısıyla (tablo sahibi rolü) çalışır.
    ALTER TABLE {{t}} ENABLE ROW LEVEL SECURITY
    """


class PostgresDeposu(TalepDeposu):
    """Supabase dahil her Postgres'te çalışır."""

    def __init__(self, url: str, tablo: str = "talepler", baglan: bool = True):
        self.url = url
        self.tablo = _tablo_adi_dogrula(tablo)
        if baglan:
            self.semayi_kur()

    @contextmanager
    def _baglanti(self) -> Iterator[Any]:
        import psycopg  # yalnızca Postgres kullanılırken yüklenir

        # prepare_threshold=None: Supabase'in transaction pooler'ı (Supavisor) hazır ifadeleri desteklemez.
        with psycopg.connect(self.url, connect_timeout=10, prepare_threshold=None) as b:
            yield b

    def _sql(self, sorgu: str) -> str:
        return super()._sql(sorgu).replace("?", "%s")

    def _ddl(self) -> str:
        # SQL yorum satırlarını at: ';' ile bölünen ifadelerde yorum sorun çıkarmasın.
        return "\n".join(s for s in ddl_postgres().splitlines() if not s.strip().startswith("--"))

    def _tabloyu_sil(self) -> None:
        """Yalnızca testler için."""
        self._calistir("DROP TABLE IF EXISTS {t}")


def depo_olustur(baglan: bool = True) -> TalepDeposu:
    """DATABASE_URL varsa Postgres/Supabase, yoksa yerel SQLite deposu döndürür."""
    url = os.getenv("DATABASE_URL")
    if url:
        return PostgresDeposu(url, baglan=baglan)
    return SqliteDeposu(os.getenv("YURTDESK_SQLITE_YOLU", "veri/yurtdesk.db"))
