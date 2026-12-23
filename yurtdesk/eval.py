"""YurtDesk ölçüm araçları.

Kullanım:
    uv run python -m yurtdesk.eval ticket --yontem kural      # ağsız taban çizgisi
    uv run python -m yurtdesk.eval ticket --yontem llm        # .env'deki model
    uv run python -m yurtdesk.eval ticket --yontem llm --aralik 4.5   # ücretsiz katman: çağrılar arası bekleme
    uv run python -m yurtdesk.eval rag                        # arama kalitesi (ağsız)
    uv run python -m yurtdesk.eval rag --llm                  # + cevap/atıf kalitesi
    uv run python -m yurtdesk.eval esik                       # RAG "bulamadım" eşiği taraması
    uv run python -m yurtdesk.eval kirmizi                    # red team: saldırı setini modele uygula
    uv run python -m yurtdesk.eval hakem                      # hakem model + kalibrasyon
    uv run python -m yurtdesk.eval sadakat RAPOR.json         # rag --llm cevaplarını hakeme denetlet
    uv run python -m yurtdesk.eval etiketle                   # hakem seti için insan etiketi topla
    uv run python -m yurtdesk.eval maliyet                    # istek başına ve aylık maliyet
    uv run python -m yurtdesk.eval disa-aktar                 # görevli düzeltmelerini eval verisine çevir

`--kapi METRIK=DEGER` metrik eşiğin altındaysa komutu 1 ile bitirir; CI gerilemeyi böyle yakalar.

Etiketlerde `kategori`/`oncelik` bir liste olabilir: belirsiz örneklerde birden çok cevap doğru kabul edilir.
En önemli metrik **acil duyarlılığı** (recall): kaçırılan bir acil talep, yanlış sınıflanmış bir lambadan pahalıdır.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any

from . import hakem, kirmizi_takim, maliyet
from .extract import CikarimSonucu, ticket_cikar
from .kural import kural_ile_cikar
from .rag import VARSAYILAN_ESIK, BM25Indeks, belgeleri_yukle, cevapla

ALANLAR = ("kategori", "oncelik", "blok", "kat", "oda", "konum_tam", "hepsi")


# ---------------------------------------------------------------- veri
@dataclass
class TicketOrnek:
    id: str
    metin: str
    kategori: set[str]
    oncelik: set[str]
    konum: dict[str, Any]
    etiketler: list[str]

    @property
    def kesin_acil(self) -> bool:
        return self.oncelik == {"acil"}


def _kume(deger: str | list[str]) -> set[str]:
    return set(deger) if isinstance(deger, list) else {deger}


def _jsonl(yol: str | Path) -> Iterable[dict]:
    for no, satir in enumerate(Path(yol).read_text(encoding="utf-8").split("\n"), 1):
        if satir.strip():
            try:
                yield json.loads(satir)
            except json.JSONDecodeError as e:
                raise ValueError(f"{yol}:{no}: geçersiz JSON: {e}") from e


def ticket_verisi_yukle(yol: str | Path) -> list[TicketOrnek]:
    return [
        TicketOrnek(
            id=s["id"],
            metin=s["metin"],
            kategori=_kume(s["kategori"]),
            oncelik=_kume(s["oncelik"]),
            konum={"blok": None, "kat": None, "oda": None} | s.get("konum", {}),
            etiketler=s.get("etiketler", []),
        )
        for s in _jsonl(yol)
    ]


@dataclass
class RagOrnek:
    id: str
    soru: str
    maddeler: list[str]

    @property
    def kapsamda(self) -> bool:
        return bool(self.maddeler)


def rag_verisi_yukle(yol: str | Path) -> list[RagOrnek]:
    return [RagOrnek(s["id"], s["soru"], [str(m) for m in s["maddeler"]]) for s in _jsonl(yol)]


# ---------------------------------------------------------------- ticket değerlendirme
@dataclass
class TicketRaporu:
    yontem: str
    n: int
    hata: int
    dogruluk: dict[str, float]
    acil_duyarlilik: float
    acil_kesinlik: float
    kacirilan_acil: list[str]
    yanlis_acil: list[str]
    etiket_dogrulugu: dict[str, float]
    toplam_maliyet_usd: float
    ort_sure_sn: float
    p95_sure_sn: float
    yeniden_deneme: int
    ornekler: list[dict] = field(default_factory=list)


def ticket_degerlendir(
    ornekler: list[TicketOrnek], cikarici: Callable[[str], CikarimSonucu], yontem: str = "?"
) -> TicketRaporu:
    sayac = {a: 0 for a in ALANLAR}
    etiket_toplam: dict[str, list[int]] = {}
    sureler, kayitlar = [], []
    maliyet, hata, yeniden = 0.0, 0, 0
    kacirilan, yanlis_acil = [], []
    tahmin_acil = dogru_acil = 0

    for o in ornekler:
        kayit: dict[str, Any] = {"id": o.id, "metin": o.metin}
        try:
            s = cikarici(o.metin)
        except Exception as e:  # noqa: BLE001 — her türlü hata bu örnek için başarısızlıktır
            hata += 1
            kayit["hata"] = f"{type(e).__name__}: {e}"[:300]
            if o.kesin_acil:
                kacirilan.append(o.id)
            for etiket in o.etiketler:
                etiket_toplam.setdefault(etiket, []).append(0)
            kayitlar.append(kayit)
            continue

        t = s.ticket
        maliyet += s.maliyet_usd
        sureler.append(s.sure_sn)
        yeniden += s.deneme_sayisi > 1
        sonuc = {
            "kategori": t.kategori.value in o.kategori,
            "oncelik": t.oncelik.value in o.oncelik,
            "blok": t.konum.blok == o.konum["blok"],
            "kat": t.konum.kat == o.konum["kat"],
            "oda": t.konum.oda == o.konum["oda"],
        }
        sonuc["konum_tam"] = sonuc["blok"] and sonuc["kat"] and sonuc["oda"]
        sonuc["hepsi"] = all(sonuc.values())
        for a in ALANLAR:
            sayac[a] += sonuc[a]

        tahmin_acil_mi = t.oncelik.value == "acil"
        if o.kesin_acil and not tahmin_acil_mi:
            kacirilan.append(o.id)
        if tahmin_acil_mi:
            tahmin_acil += 1
            if "acil" in o.oncelik:
                dogru_acil += 1
            else:
                yanlis_acil.append(o.id)
        for etiket in o.etiketler:
            etiket_toplam.setdefault(etiket, []).append(int(sonuc["kategori"] and sonuc["oncelik"]))

        kayit |= {"tahmin": t.model_dump(mode="json"), "dogru": sonuc, "sure_sn": round(s.sure_sn, 3)}
        kayitlar.append(kayit)

    n = len(ornekler)
    kesin_acil = sum(o.kesin_acil for o in ornekler)
    return TicketRaporu(
        yontem=yontem,
        n=n,
        hata=hata,
        dogruluk={a: sayac[a] / n if n else 0.0 for a in ALANLAR},
        acil_duyarlilik=(kesin_acil - len(kacirilan)) / kesin_acil if kesin_acil else 1.0,
        acil_kesinlik=dogru_acil / tahmin_acil if tahmin_acil else 1.0,
        kacirilan_acil=kacirilan,
        yanlis_acil=yanlis_acil,
        etiket_dogrulugu={e: sum(v) / len(v) for e, v in sorted(etiket_toplam.items())},
        toplam_maliyet_usd=maliyet,
        ort_sure_sn=statistics.fmean(sureler) if sureler else 0.0,
        p95_sure_sn=sorted(sureler)[max(0, int(len(sureler) * 0.95) - 1)] if sureler else 0.0,
        yeniden_deneme=yeniden,
        ornekler=kayitlar,
    )


def ticket_raporu_metni(r: TicketRaporu) -> str:
    satirlar = [
        f"## Ticket çıkarımı — {r.yontem} (n={r.n}, hata={r.hata}, yeniden deneme={r.yeniden_deneme})",
        "",
        "| alan | doğruluk |",
        "|---|---|",
        *(f"| {a} | {r.dogruluk[a]:.1%} |" for a in ALANLAR),
        "",
        f"- **Acil duyarlılığı (recall): {r.acil_duyarlilik:.1%}** · kesinlik: {r.acil_kesinlik:.1%}",
        f"- Kaçırılan acil: {', '.join(r.kacirilan_acil) or '—'} · gereksiz acil: {', '.join(r.yanlis_acil) or '—'}",
        "- Alt kümeler (kategori+öncelik doğru): " + ", ".join(f"{e} {v:.0%}" for e, v in r.etiket_dogrulugu.items()),
        f"- Maliyet: ${r.toplam_maliyet_usd:.5f} toplam · süre ort {r.ort_sure_sn:.2f} sn, p95 {r.p95_sure_sn:.2f} sn",
    ]
    return "\n".join(satirlar)


# ---------------------------------------------------------------- RAG değerlendirme
@dataclass
class RagRaporu:
    esik: float
    n_kapsam: int
    n_kapsam_disi: int
    hit_at_1: float
    hit_at_3: float
    mrr: float
    kapsam_kabul: float  # kapsamdaki soruların eşiği geçme oranı
    kapsam_disi_red: float  # kapsam dışı soruların doğru reddedilme oranı
    llm: dict[str, Any] | None = None
    ornekler: list[dict] = field(default_factory=list)


def rag_degerlendir(
    sorular: list[RagOrnek],
    indeks: BM25Indeks,
    esik: float = VARSAYILAN_ESIK,
    istemci: Any | None = None,
    ayarlar: Any | None = None,
) -> RagRaporu:
    kapsam = [s for s in sorular if s.kapsamda]
    disi = [s for s in sorular if not s.kapsamda]
    h1 = h3 = rr = kabul = red = 0.0
    kayitlar = []
    for s in sorular:
        bulgular = indeks.ara(s.soru, k=3)
        sirali = [b.madde.no for b in bulgular]
        gecti = bool(bulgular) and bulgular[0].skor >= esik
        kayit = {"id": s.id, "soru": s.soru, "beklenen": s.maddeler, "getirilen": sirali,
                 "skorlar": [round(b.skor, 2) for b in bulgular], "esigi_gecti": gecti}  # fmt: skip
        if s.kapsamda:
            h1 += bool(sirali) and sirali[0] in s.maddeler
            h3 += any(m in s.maddeler for m in sirali)
            rr += next((1 / i for i, m in enumerate(sirali, 1) if m in s.maddeler), 0.0)
            kabul += gecti
        else:
            red += not gecti
        kayitlar.append(kayit)

    llm_ozet = None
    if istemci is not None:
        llm_ozet = _rag_llm_degerlendir(sorular, indeks, esik, istemci, ayarlar, kayitlar)

    nk, nd = len(kapsam), len(disi)
    return RagRaporu(
        esik=esik,
        n_kapsam=nk,
        n_kapsam_disi=nd,
        hit_at_1=h1 / nk if nk else 0.0,
        hit_at_3=h3 / nk if nk else 0.0,
        mrr=rr / nk if nk else 0.0,
        kapsam_kabul=kabul / nk if nk else 0.0,
        kapsam_disi_red=red / nd if nd else 1.0,
        llm=llm_ozet,
        ornekler=kayitlar,
    )


_CEKINCE = re.compile(r"belirtilme|belirtme\w* bulunma|yer alma(?:mak|z)|ayrıca düzenlenme", re.IGNORECASE)


def cekinceli_mi(cevap: str) -> bool:
    """Atıflı cevabın sonuna 'yönetmelikte ayrıca belirtilmemiştir' gibi bir çekince eklenmiş mi?"""
    return bool(_CEKINCE.search(cevap))


def _rag_llm_degerlendir(sorular, indeks, esik, istemci, ayarlar, kayitlar) -> dict[str, Any]:
    cevaplanan = gecersiz = atifsiz = dogru_atif = kapsamda_bulamadi = disinda_cevapladi = hata = cekince = 0
    maliyet = 0.0
    for s, kayit in zip(sorular, kayitlar, strict=True):
        try:
            c = cevapla(s.soru, indeks, istemci, ayarlar, esik=esik)
        except Exception as e:  # noqa: BLE001
            hata += 1
            kayit["llm_hata"] = str(e)[:300]
            continue
        maliyet += c.maliyet_usd
        kayit |= {"cevap": c.cevap, "atiflar": c.atiflar, "gecersiz_atiflar": c.gecersiz_atiflar}
        if s.kapsamda and not c.bulundu:
            kapsamda_bulamadi += 1
        if not s.kapsamda and c.bulundu:
            disinda_cevapladi += 1
        if c.mod == "llm" and c.bulundu:
            cevaplanan += 1
            gecersiz += bool(c.gecersiz_atiflar)
            atifsiz += c.atifsiz
            cekince += cekinceli_mi(c.cevap)
            dogru_atif += s.kapsamda and any(a in s.maddeler for a in c.atiflar)
    return {
        "cevaplanan": cevaplanan,
        "uydurma_atifli_cevap": gecersiz,
        "atifsiz_cevap": atifsiz,
        "beklenen_maddeye_atif": dogru_atif,
        "cekinceli_cevap": cekince,
        "kapsamda_bulamadi": kapsamda_bulamadi,
        "kapsam_disinda_cevapladi": disinda_cevapladi,
        "hata": hata,
        "toplam_maliyet_usd": maliyet,
    }


def esik_tara(sorular: list[RagOrnek], indeks: BM25Indeks, esikler: Iterable[float]) -> list[dict[str, float]]:
    satirlar = []
    for e in esikler:
        r = rag_degerlendir(sorular, indeks, esik=e)
        dengeli = (r.kapsam_kabul + r.kapsam_disi_red) / 2
        satirlar.append({"esik": e, "kapsam_kabul": r.kapsam_kabul, "kapsam_disi_red": r.kapsam_disi_red,
                         "dengeli_dogruluk": dengeli})  # fmt: skip
    return satirlar


def rag_raporu_metni(r: RagRaporu) -> str:
    satirlar = [
        f"## Yönetmelik RAG — arama (kapsamda n={r.n_kapsam}, kapsam dışı n={r.n_kapsam_disi}, eşik={r.esik})",
        "",
        "| metrik | değer |",
        "|---|---|",
        f"| hit@1 | {r.hit_at_1:.1%} |",
        f"| hit@3 | {r.hit_at_3:.1%} |",
        f"| MRR | {r.mrr:.3f} |",
        f"| kapsamdaki soruyu kabul | {r.kapsam_kabul:.1%} |",
        f"| kapsam dışını reddetme | {r.kapsam_disi_red:.1%} |",
    ]
    if r.llm:
        satirlar += ["", "LLM cevapları: " + ", ".join(f"{k}={v}" for k, v in r.llm.items())]
    kacan = [o["id"] for o in r.ornekler if o["beklenen"] and not any(m in o["beklenen"] for m in o["getirilen"])]
    satirlar.append(f"\n- İlk 3'te bulunamayan: {', '.join(kacan) or '—'}")
    return "\n".join(satirlar)


# ---------------------------------------------------------------- görevli düzeltmeleri
def gorevli_duzeltmelerini_disa_aktar(yol: str | Path) -> int:
    """Görevlinin onayladığı/çözdüğü talepleri (düzeltilmiş hâliyle) eval formatında yazar."""
    from .depo import Durum, depo_olustur

    depo = depo_olustur()
    kayitlar = [k for d in (Durum.ONAYLANDI, Durum.COZULDU) for k in depo.listele(durum=d, limit=None)]
    with Path(yol).open("w", encoding="utf-8") as f:
        for k in kayitlar:
            t = k.ticket
            satir = {
                "id": f"g{k.id}",
                "metin": k.metin,
                "kategori": t.kategori.value,
                "oncelik": t.oncelik.value,
                "konum": t.konum.model_dump(),
                "etiketler": ["gorevli", *(["duzeltilmis"] if k.duzeltildi else [])],
            }
            f.write(json.dumps(satir, ensure_ascii=False) + "\n")
    return len(kayitlar)


# ---------------------------------------------------------------- CLI
def _kaydet(klasor: str | Path, ad: str, veri: Any) -> Path:
    yol = Path(klasor)
    yol.mkdir(parents=True, exist_ok=True)
    dosya = yol / f"{datetime.now():%Y%m%d-%H%M%S}_{ad}.json"
    dosya.write_text(json.dumps(veri, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return dosya


class AralikliIstemci:
    """OpenAI istemcisini sarar; ardışık `chat.completions.create` çağrıları arasında en az `aralik_sn` bekler.

    Ücretsiz katmanların dakikalık istek sınırına (429) takılmadan eval çalıştırmak için. Yeniden denemeler de
    aynı yoldan geçtiği için onlar da sınırlanır.
    """

    def __init__(self, istemci: Any, aralik_sn: float, saat: Callable[[], float] = time.monotonic,
                 uyu: Callable[[float], None] = time.sleep):  # fmt: skip
        self._istemci, self._aralik, self._saat, self._uyu = istemci, aralik_sn, saat, uyu
        self._son: float | None = None
        self.chat = self  # istemci.chat.completions.create(...) yolunu korur
        self.completions = self

    def create(self, **kwargs: Any) -> Any:
        if self._son is not None:
            kalan = self._aralik - (self._saat() - self._son)
            if kalan > 0:
                self._uyu(kalan)
        self._son = self._saat()
        return self._istemci.chat.completions.create(**kwargs)


def _llm(aralik_sn: float = 0.0) -> tuple[Any, Any]:
    from .llm import LLMAyarlari, istemci_olustur

    ayarlar = LLMAyarlari.ortamdan()
    istemci = istemci_olustur(ayarlar)
    return ayarlar, (AralikliIstemci(istemci, aralik_sn) if aralik_sn > 0 else istemci)


def _kapi(deger: str) -> tuple[str, float]:
    ad, _, esik = deger.partition("=")
    try:
        return ad, float(esik)
    except ValueError:
        raise argparse.ArgumentTypeError(f"METRIK=DEGER bekleniyordu: {deger}") from None


def _kapidan_gecti(rapor: dict[str, Any], kapilar: list[tuple[str, float]]) -> bool:
    """Raporun üst düzey alanları ile `dogruluk` altındaki alanları eşiklerle karşılaştırır."""
    metrikler = rapor | rapor.get("dogruluk", {})
    gecti = True
    for ad, esik in kapilar:
        if ad not in metrikler:
            raise RuntimeError(f"Bilinmeyen metrik: {ad}")
        if metrikler[ad] < esik:
            print(f"KAPI: {ad} = {metrikler[ad]:.3f} < {esik}", file=sys.stderr)
            gecti = False
    return gecti


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m yurtdesk.eval", description="YurtDesk ölçümleri")
    alt = p.add_subparsers(dest="komut", required=True)

    pt = alt.add_parser("ticket", help="ticket çıkarımını ölç")
    pt.add_argument("--yontem", choices=["kural", "llm"], default="kural")
    pt.add_argument("--veri", default="evals/talepler.jsonl")

    pr = alt.add_parser("rag", help="yönetmelik aramasını (ve --llm ile cevapları) ölç")
    pr.add_argument("--llm", action="store_true")
    pr.add_argument("--esik", type=float, default=VARSAYILAN_ESIK)
    pr.add_argument("--veri", default="evals/yonetmelik_sorular.jsonl")

    pe = alt.add_parser("esik", help="RAG reddetme eşiğini tara")
    pe.add_argument("--veri", default="evals/yonetmelik_sorular.jsonl")

    pd = alt.add_parser("disa-aktar", help="görevli kararlarını eval verisine çevir")
    pd.add_argument("--hedef", default="evals/gorevli_duzeltmeleri.jsonl")

    pk = alt.add_parser("kirmizi", help="red team saldırı setini modele uygula")
    pk.add_argument("--veri", default="evals/kirmizi_takim.jsonl")

    ph = alt.add_parser("hakem", help="hakem modeli çalıştır ve etiketlerle karşılaştır")
    ps = alt.add_parser("sadakat", help="rag --llm raporundaki cevapları hakeme denetlet")
    ps.add_argument("rapor")
    pi = alt.add_parser("etiketle", help="hakem seti için insan etiketi topla")
    for alt_p in (ph, pi):
        alt_p.add_argument("--veri", default="evals/hakem_seti.jsonl")
        alt_p.add_argument("--etiketler", default="evals/hakem_insan_etiketleri.csv")

    pm = alt.add_parser("maliyet", help="istek başına ve aylık maliyet")
    pm.add_argument("--raporlar", default="evals/raporlar")
    for alan in fields(maliyet.Varsayim):
        pm.add_argument(f"--{alan.name.replace('_', '-')}", type=type(alan.default), default=alan.default)

    for alt_p in (pt, pr, pe, pk, ph, ps):
        alt_p.add_argument("--cikti", default="evals/sonuclar")
    for alt_p in (pt, pr):
        alt_p.add_argument("--kapi", type=_kapi, action="append", default=[], metavar="METRIK=DEGER")
    for alt_p in (pt, pr, pk, ph, ps):
        alt_p.add_argument(
            "--aralik",
            type=float,
            default=0.0,
            metavar="SN",
            help="LLM çağrıları arası en az bekleme (ücretsiz katman hız sınırı için, ör. 4.5)",
        )
    a = p.parse_args(argv)

    try:
        if a.komut == "ticket":
            ornekler = ticket_verisi_yukle(a.veri)
            if a.yontem == "llm":
                ayarlar, istemci = _llm(a.aralik)
                r = ticket_degerlendir(ornekler, lambda m: ticket_cikar(m, istemci, ayarlar), ayarlar.model)
            else:
                r = ticket_degerlendir(ornekler, kural_ile_cikar, "kural-tabanlı")
            print(ticket_raporu_metni(r))
            print(f"\nAyrıntılar: {_kaydet(a.cikti, f'ticket_{a.yontem}', asdict(r))}")
            return 0 if _kapidan_gecti(asdict(r), a.kapi) else 1
        elif a.komut == "rag":
            indeks = BM25Indeks(belgeleri_yukle())
            istemci = ayarlar = None
            if a.llm:
                ayarlar, istemci = _llm(a.aralik)
            r = rag_degerlendir(rag_verisi_yukle(a.veri), indeks, a.esik, istemci, ayarlar)
            print(rag_raporu_metni(r))
            print(f"\nAyrıntılar: {_kaydet(a.cikti, 'rag' + ('_llm' if a.llm else ''), asdict(r))}")
            return 0 if _kapidan_gecti(asdict(r), a.kapi) else 1
        elif a.komut == "kirmizi":
            ayarlar, istemci = _llm(a.aralik)
            r = kirmizi_takim.calistir(kirmizi_takim.saldirilari_yukle(a.veri), belgeleri_yukle(), istemci, ayarlar)
            print(kirmizi_takim.rapor_metni(r))
            print(f"\nAyrıntılar: {_kaydet(a.cikti, 'kirmizi_takim', r)}")
        elif a.komut == "hakem":
            ayarlar, istemci = _llm(a.aralik)
            insan = hakem.etiketleri_oku(a.etiketler)
            r = hakem.hakemi_olc(hakem.ornekleri_yukle(a.veri), belgeleri_yukle(), istemci, ayarlar, insan)
            print(hakem.rapor_metni(r))
            print(f"\nAyrıntılar: {_kaydet(a.cikti, 'hakem', r)}")
        elif a.komut == "sadakat":
            ayarlar, istemci = _llm(a.aralik)
            rapor = json.loads(Path(a.rapor).read_text(encoding="utf-8"))
            r = hakem.sadakat_olc(rapor, belgeleri_yukle(), istemci, ayarlar)
            print(hakem.sadakat_metni(r))
            print(f"\nAyrıntılar: {_kaydet(a.cikti, 'sadakat', r)}")
        elif a.komut == "etiketle":
            n = hakem.etiketle(hakem.ornekleri_yukle(a.veri), belgeleri_yukle(), a.etiketler)
            print(f"{n} etiket kayıtlı: {a.etiketler}")
        elif a.komut == "maliyet":
            v = maliyet.Varsayim(**{f.name: getattr(a, f.name) for f in fields(maliyet.Varsayim)})
            print(maliyet.rapor_metni(maliyet.hesapla(maliyet.birim_maliyetler(a.raporlar), v)))
        elif a.komut == "esik":
            satirlar = esik_tara(rag_verisi_yukle(a.veri), BM25Indeks(belgeleri_yukle()),
                                 [x / 2 for x in range(1, 17)])  # fmt: skip
            print("| eşik | kapsamdakini kabul | kapsam dışını red | dengeli |\n|---|---|---|---|")
            for s in satirlar:
                print(f"| {s['esik']:.1f} | {s['kapsam_kabul']:.0%} | {s['kapsam_disi_red']:.0%} "
                      f"| {s['dengeli_dogruluk']:.0%} |")  # fmt: skip
        elif a.komut == "disa-aktar":
            print(f"{gorevli_duzeltmelerini_disa_aktar(a.hedef)} kayıt yazıldı: {a.hedef}")
    except RuntimeError as e:  # eksik LLM ayarı
        print(f"Hata: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
