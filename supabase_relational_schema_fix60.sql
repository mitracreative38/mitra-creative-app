-- Fix 60 — Pajak & SPT Tahunan (OPSIONAL)
-- Aplikasi memakai sinkron kolom adaptif: tanpa SQL ini aplikasi tetap
-- berjalan normal, hanya saja NPWP & penanda masa pajak setoran PPh Final
-- tidak ikut tersimpan di Supabase (tetap tersimpan di perangkat).
-- Jalankan di Supabase SQL Editor bila ingin sinkron penuh.

alter table company_profile add column if not exists npwp text;
alter table company_profile add column if not exists npwp_owner text;
alter table kas_usaha_transaksi add column if not exists pajak_masa text;
