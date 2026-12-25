-- Fix 61 — Pembagian omzet pajak CV vs Pribadi (OPSIONAL)
-- Aplikasi memakai sinkron kolom adaptif: tanpa SQL ini aplikasi tetap
-- berjalan normal, hanya saja pengaturan pajak (aturan klien CV/Pribadi,
-- perlakuan pajak Laba Rugi) dan pilihan "Pajak atas nama" per transaksi
-- tidak ikut tersimpan di Supabase (tetap tersimpan di perangkat).
-- Jalankan di Supabase SQL Editor bila ingin sinkron penuh.

alter table company_profile add column if not exists pengaturan_pajak jsonb default '{}'::jsonb;
alter table kas_usaha_transaksi add column if not exists wp_pajak text;
