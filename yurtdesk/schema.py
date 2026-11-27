"""Talep (ticket) şeması ve doğrulayıcılar.

LLM'in ürettiği JSON bu şemadan geçmeden hiçbir yere kaydedilmez.
"""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class Kategori(str, Enum):
    TESISAT = "tesisat"
    ELEKTRIK = "elektrik"
    INTERNET = "internet"
    TEMIZLIK = "temizlik"
    GURULTU = "gürültü"
    DIGER = "diğer"


class Oncelik(str, Enum):
    DUSUK = "düşük"
    NORMAL = "normal"
    ACIL = "acil"


# Modeller bazen Türkçe karakterleri düşürür ("gurultu", "dusuk") veya büyük harf kullanır.
_ASCII_ESLEME = {
    "gurultu": "gürültü",
    "diger": "diğer",
    "dusuk": "düşük",
}

_ODA_DESENI = re.compile(r"^\d{1,4}$")
_BLOK_DESENI = re.compile(r"^[A-Z]$")


def _normalize_enum_metni(deger: object) -> object:
    """Enum değerini küçük harfe çevirir ve ASCII yazımları Türkçeye eşler."""
    if not isinstance(deger, str):
        return deger
    # "İ".lower() birleşik nokta üretir; önce düz "i" yap. "I" -> "i" bırakılır ki "ACIL" -> "acil" olsun.
    metin = deger.strip().replace("İ", "i").lower()
    return _ASCII_ESLEME.get(metin, metin)


class Konum(BaseModel):
    blok: str | None = Field(default=None, description="Tek harfli blok adı, örn. 'B'")
    kat: int | None = Field(default=None, ge=0, le=20, description="Kat numarası (zemin = 0)")
    oda: str | None = Field(default=None, description="Oda numarası, yalnızca rakam, örn. '312'")

    # Doğrulayıcı 1: blok tek büyük harf olmalı ("b blok" -> "B").
    @field_validator("blok", mode="before")
    @classmethod
    def blok_tek_harf(cls, v: object) -> object:
        if v is None or v == "":
            return None
        if not isinstance(v, str):
            raise ValueError("blok metin olmalı")
        temiz = re.sub(r"(?i)\s*blok\s*", "", v).strip().upper()
        if not _BLOK_DESENI.match(temiz):
            raise ValueError(f"blok tek harf olmalı, gelen: {v!r}")
        return temiz

    # Doğrulayıcı 2: oda numarası 1-4 haneli rakam olmalı.
    @field_validator("oda", mode="before")
    @classmethod
    def oda_rakam(cls, v: object) -> object:
        if v is None or v == "":
            return None
        temiz = str(v).strip()
        if not _ODA_DESENI.match(temiz):
            raise ValueError(f"oda numarası 1-4 haneli rakam olmalı, gelen: {v!r}")
        return temiz


class Ticket(BaseModel):
    kategori: Kategori
    oncelik: Oncelik
    konum: Konum = Field(default_factory=Konum)
    ozet: str = Field(min_length=5, max_length=200, description="Görevli için tek cümlelik özet")
    gerekce: str | None = Field(default=None, max_length=300, description="Öncelik gerekçesi")

    # Doğrulayıcı 3: enum alanlarını normalize et (büyük harf / ASCII yazım).
    @field_validator("kategori", "oncelik", mode="before")
    @classmethod
    def enum_normalize(cls, v: object) -> object:
        return _normalize_enum_metni(v)

    @field_validator("ozet", "gerekce", mode="before")
    @classmethod
    def bosluk_temizle(cls, v: object) -> object:
        if isinstance(v, str):
            v = " ".join(v.split())
            return v or None
        return v

    # Doğrulayıcı 4: acil önceliğin gerekçesi zorunlu.
    @model_validator(mode="after")
    def acil_ise_gerekce_zorunlu(self) -> "Ticket":
        if self.oncelik is Oncelik.ACIL and not self.gerekce:
            raise ValueError("öncelik 'acil' ise gerekçe zorunludur")
        return self
