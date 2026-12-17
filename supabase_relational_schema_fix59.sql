-- Fix 59 (OPSIONAL tapi disarankan): Pinjaman Bank / Leasing.
-- 1. Kolom pinjaman_bank di company_profile: daftar pinjaman (bank, pokok,
--    angsuran, tenor) ikut tersinkron antar perangkat.
-- 2. Kolom sumber_pinjaman_id di kas_usaha_transaksi: transaksi pencairan/
--    angsuran tetap tertaut ke pinjamannya di perangkat lain, sehingga
--    "Sisa Pokok" dan Neraca konsisten di mana pun dibuka.
-- Tanpa SQL ini aplikasi tetap jalan (kolomnya dilepas otomatis saat
-- sinkron), tapi data pinjaman hanya tersimpan di perangkat ini.
alter table company_profile add column if not exists pinjaman_bank jsonb;
alter table kas_usaha_transaksi add column if not exists sumber_pinjaman_id text;
