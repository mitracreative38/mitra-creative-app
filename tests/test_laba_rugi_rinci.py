from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-25): "laporan keuangan laba rugi kenapa masih
# kosong? harusnya selalu update dan lebih terperinci seperti contoh (Laba
# Rugi Fiskal: Komersial | Koreksi Positif | Negatif | Fiskal) ... agar bisa
# buat laporan keuangan dan kesehatan bisnis untuk mencari pinjaman bank".
# Penyebab "kosong": periode bawaan hanya bulan berjalan & panel Rekap Pajak
# di atas kosong sebelum tombol Hitung. Diuji:
# 1. Periode bawaan = awal tahun s.d. hari ini; Rekap Pajak ikut terisi.
# 2. Laporan rinci: pengelompokan & total (pendapatan usaha, beban pokok,
#    laba kotor, beban usaha, laba usaha, lain-lain, laba bersih) selaras
#    dengan computeLabaRugi (laba basis kas) & penyusutan Aset Tetap.
# 3. Mode PPh Final: laba fiskal 0; mode tarif umum: koreksi PPh Final (+),
#    pengembalian dana (-), penyusutan komersial vs fiskal; pilihan tersimpan.
# 4. Kesehatan usaha: EBITDA, DSCR, rasio lancar, DER, kemampuan cicilan.
# 5. Laba Rugi per bulan: total 12 bulan = laporan setahun.
# 6. Tombol periode cepat.
# 7. Cetak, Export CSV & Export Excel memuat laporan rinci tanpa error.

SEED = """() => {
  state.kasUsaha.transactions = [];
  state.kasUsaha.saldoAwal = 100000000;
  state.periodeTerkunci = '';
  state.proyek = state.proyek.filter(p => !p.id.startsWith('demo'));
  const t = (id, tanggal, tipe, kategori, jumlah, extra) => Object.assign({ id, tanggal, tipe, kategori, jumlah, status: 'lunas', keterangan: kategori }, extra || {});
  state.kasUsaha.transactions.push(
    t('a1', '2026-02-10', 'Masuk', 'Pendapatan Jasa', 300000000),
    t('a2', '2026-06-10', 'Masuk', 'Pendapatan Jasa', 200000000),
    t('a3', '2026-06-12', 'Masuk', 'Pengembalian Dana/Non-Pendapatan', 5000000),
    t('a4', '2026-07-01', 'Masuk', 'Pendapatan Jasa', 50000000, { status: 'pending' }),
    t('b1', '2026-02-12', 'Keluar', 'Biaya Bahan', 120000000),
    t('b2', '2026-06-15', 'Keluar', 'Biaya Upah/Tenaga', 80000000),
    t('b3', '2026-06-20', 'Keluar', 'Biaya Subkontraktor', 50000000),
    t('c1', '2026-03-01', 'Keluar', 'Biaya Operasional', 10000000),
    t('c2', '2026-12-18', 'Keluar', 'Biaya Operasional', 20000000, { keterangan: 'Penyesuaian rekonsiliasi bank 2026: biaya operasional & material yang belum tercatat rinci' }),
    t('c3', '2026-04-01', 'Keluar', 'Biaya Transport', 4000000),
    t('c4', '2026-03-15', 'Keluar', 'Pajak PPh Final', 1500000),
    t('d1', '2026-05-01', 'Keluar', 'Beban Bunga Pinjaman', 3000000, { sumberPinjamanId: 'pj1' }),
    t('d2', '2026-05-01', 'Keluar', 'Angsuran Pokok Pinjaman', 12000000, { sumberPinjamanId: 'pj1' }),
    t('e1', '2026-08-01', 'Keluar', 'Prive/Gaji Owner', 30000000),
    t('e2', '2026-01-05', 'Keluar', 'Pembelian Aset Tetap', 96000000),
    t('e3', '2026-09-01', 'Keluar', 'Biaya Lain-lain', 999, { status: 'menunggu_persetujuan' })
  );
  state.asetTetap = [{ id: 'at1', nama: 'Mobil', kategori: 'Kendaraan', tanggalBeli: '2026-01-05', hargaBeli: 96000000, nilaiResidu: 0, umurTahun: 4, status: 'aktif' }];
  state.pinjamanBank = [{ id: 'pj1', nama: 'KUR', tanggal: '2025-06-01', pokok: 120000000, angsuranPokok: 2000000, bungaBulan: 500000, tenorBulan: 60 }];
  state.utangUsaha = [];
  state.skemaPajakLr = 'final';
  saveState();
}"""

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.on("dialog", lambda d: d.accept())
    page.goto("http://localhost:8944/index.html")
    page.wait_for_timeout(1200)
    page.evaluate("window.print = () => document.body.classList.remove('printing-quote')")
    page.evaluate(SEED)

    # --- 1. periode bawaan & rekap pajak ---
    page.evaluate("() => { document.getElementById('lr_mulai').value = ''; document.getElementById('lr_selesai').value = ''; showPage('laporan'); showSubtab('lk', 'labarugi'); }")
    page.wait_for_timeout(200)
    hari = page.evaluate("hariIniIso()")
    assert page.input_value("#lr_mulai") == hari[:4] + "-01-01" and page.input_value("#lr_selesai") == hari, "periode bawaan = awal tahun s.d. hari ini"
    assert page.input_value("#pjk_mulai") == hari[:4] + "-01-01" and page.input_value("#pjk_selesai") == hari, "rekap pajak ikut periode"
    print("Skenario 1 (periode bawaan setahun berjalan, rekap pajak terisi) OK")

    # --- 2. laporan rinci setahun ---
    page.evaluate("() => { document.getElementById('lr_mulai').value = '2026-01-01'; document.getElementById('lr_selesai').value = '2026-12-31'; renderLabaRugi(); }")
    r = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final')")
    lr = page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31')")
    peny = 96000000 / 48 * 11  # garis lurus 4 th, 11 bulan penuh (5 Jan - 31 Des)
    assert r["pendapatanUsaha"] == 500000000, r["pendapatanUsaha"]
    assert r["bebanPokok"] == 250000000 and r["labaKotor"] == 250000000
    assert abs(r["penyusutan"] - round(peny)) <= 1, r["penyusutan"]
    assert r["bebanUsaha"] == 10000000 + 20000000 + 4000000 + 1500000 + r["penyusutan"], r["bebanUsaha"]
    assert r["lainBersih"] == 5000000 - 3000000
    assert r["labaBasisKas"] == lr["labaBersih"] == 500000000 + 5000000 - 250000000 - 34000000 - 1500000 - 3000000, (r["labaBasisKas"], lr["labaBersih"])
    assert r["labaBersih"] == lr["labaBersih"] - r["penyusutan"]
    assert r["labaFiskal"] == 0, "PP 55: laba fiskal 0"
    labels = [b["label"] for b in r["baris"]]
    assert "Penyusutan rekonsiliasi" not in labels and any(l.startswith("Penyesuaian rekonsiliasi bank") for l in labels)
    assert r["pphFinalTerutang"] == 1500000 + 1000000, r["pphFinalTerutang"]
    teks = page.evaluate("document.getElementById('lr_rinciTable').textContent")
    for kata in ["PENDAPATAN USAHA", "BEBAN POKOK PENDAPATAN", "LABA KOTOR", "BEBAN USAHA", "LABA USAHA", "PENDAPATAN & BEBAN LAIN-LAIN", "LABA BERSIH"]:
        assert kata in teks, kata
    print("Skenario 2 (laporan rinci: kelompok & total selaras dengan laba basis kas) OK")

    # --- 3. mode tarif umum ---
    page.select_option("#lr_skemaPajak", "umum")
    page.wait_for_timeout(150)
    assert page.evaluate("state.pengaturanPajak.skemaLr") == "umum"
    u = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'umum')")
    by = {b["label"]: b for b in u["baris"] if b["jenis"] == "item"}
    assert by["Beban PPh Final 0,5% (PP 55/2022)"]["positif"] == 1500000
    assert by["Pengembalian dana (bukan pendapatan)"]["negatif"] == 5000000
    assert by["Penyesuaian rekonsiliasi bank (biaya operasional & material belum dirinci)"]["positif"] == 20000000
    peny_fiskal = 96000000 / 96 * 12  # kelompok II 8 th, mulai bulan perolehan (12 bulan)
    assert abs(u["penyusutanFiskal"] - round(peny_fiskal)) <= 1, u["penyusutanFiskal"]
    b_peny = by["Beban penyusutan aset tetap (non-kas)"]
    assert b_peny["positif"] == u["penyusutan"] - u["penyusutanFiskal"], b_peny
    assert u["labaFiskal"] == u["labaBersih"] + 1500000 - 5000000 + 20000000 + b_peny["positif"] - b_peny["negatif"], u["labaFiskal"]
    assert u["pphUmumEstimasi"] > 0 and abs(u["pphUmumEstimasi"] - round((u["labaFiskal"] // 1000 * 1000) * 0.11)) <= 1, u["pphUmumEstimasi"]
    page.select_option("#lr_skemaPajak", "final")
    page.wait_for_timeout(150)
    print("Skenario 3 (mode tarif umum: koreksi fiskal otomatis, pilihan tersimpan) OK")

    # --- 4. kesehatan usaha ---
    k = page.evaluate("computeKesehatanUsaha('2026-01-01', '2026-12-31', 'final')")
    ebitda = r["labaBersih"] + 3000000 + 1500000 + r["penyusutan"]
    assert abs(k["ebitda"] - ebitda) < 1, (k["ebitda"], ebitda)
    dscr = next(x for x in k["rasio"] if x["kunci"] == "dscr")
    assert abs(dscr["nilai"] - ebitda / 15000000) < 1e-9 and dscr["status"] == "baik"
    assert k["cicilanBulanan"] == 2500000
    nr = page.evaluate("computeNeraca('2026-12-31')")
    cr = next(x for x in k["rasio"] if x["kunci"] == "cr")
    aset_lancar = nr["saldoKas"] + nr["piutangUsaha"] + nr["nilaiStok"] + nr["piutangKaryawan"]
    assert abs(cr["nilai"] - aset_lancar / 24000000) < 1e-9, cr  # sisa 108jt, porsi 12 bln = 24jt
    der = next(x for x in k["rasio"] if x["kunci"] == "der")
    assert abs(der["nilai"] - nr["totalKewajiban"] / nr["modalPemilik"]) < 1e-9
    assert k["kapasitasCicilan"] == max(0, round(ebitda / (365 / 30.4375) / 1.25 - 2500000)), k["kapasitasCicilan"]
    assert "Kesimpulan" in page.evaluate("document.getElementById('lr_kesehatanRingkas').textContent")
    assert page.locator("#lr_kesehatanTable tbody tr").count() == 8
    print("Skenario 4 (kesehatan usaha: EBITDA, DSCR, rasio lancar, DER, kemampuan cicilan) OK")

    # --- 5. per bulan = setahun ---
    bulan = page.evaluate("labaRugiPerBulan('2026', 'final')")
    assert len(bulan) == 12
    for kk in ["pendapatanUsaha", "bebanPokok", "labaKotor", "lainBersih"]:
        assert abs(sum(d[kk] for d in bulan) - r[kk]) < 1, kk
    assert abs(sum(d["labaBersih"] for d in bulan) - r["labaBersih"]) <= 12, (sum(d["labaBersih"] for d in bulan), r["labaBersih"])
    assert page.locator("#lr_bulananTable tbody tr").count() == 13
    print("Skenario 5 (laba rugi per bulan: total 12 bulan = setahun) OK")

    # --- 6. periode cepat ---
    page.click("[data-lr-periode='tahunLalu']")
    assert page.input_value("#lr_mulai") == f"{int(hari[:4]) - 1}-01-01" and page.input_value("#lr_selesai") == f"{int(hari[:4]) - 1}-12-31"
    page.click("[data-lr-periode='tahunIni']")
    assert page.input_value("#lr_mulai") == hari[:4] + "-01-01" and page.input_value("#lr_selesai") == hari
    print("Skenario 6 (tombol periode cepat) OK")

    # --- 7. cetak, CSV, Excel ---
    page.evaluate("() => { document.getElementById('lr_mulai').value = '2026-01-01'; document.getElementById('lr_selesai').value = '2026-12-31'; document.getElementById('nr_tanggal').value = '2026-12-31'; renderLabaRugi(); }")
    page.click("#lk_printBtn")
    page.wait_for_timeout(200)
    cetak = page.evaluate("document.getElementById('printArea').textContent")
    for kata in ["LAPORAN LABA RUGI", "Koreksi Fiskal", "LABA KOTOR", "Laba Rugi per Bulan", "Rasio Kesehatan Usaha", "Neraca (Ringkasan)"]:
        assert kata in cetak, kata
    csv = page.evaluate("""() => { let hasil = null; const lama = downloadFile;
      downloadFile = (n, isi) => { hasil = [n, isi]; }; document.getElementById('lr_exportCsv').click(); downloadFile = lama; return hasil; }""")
    assert csv and "LABA KOTOR" in csv[1] and "Koreksi Positif" in csv[1], csv
    sheets = page.evaluate("""() => { const nama = []; const lama = window.XLSX;
      window.XLSX = { utils: { book_new: () => ({}), json_to_sheet: rows => rows, book_append_sheet: (wb, ws, n) => nama.push([n, ws.length]) }, writeFile: () => nama.push(['tulis', 0]) };
      document.getElementById('lk_exportExcelBtn').click(); window.XLSX = lama; return nama; }""")
    nama = [s[0] for s in sheets]
    for n in ["Laba Rugi", "Laba Rugi per Bulan", "Kesehatan Usaha", "Rincian Kategori", "Neraca", "tulis"]:
        assert n in nama, (n, nama)
    print("Skenario 7 (cetak, CSV & Excel memuat laporan rinci) OK")

    # --- 8. beban luar biasa (musibah kecelakaan) ---
    k0 = page.evaluate("computeKesehatanUsaha('2026-01-01', '2026-12-31', 'final')")
    page.evaluate("() => state.kasUsaha.transactions.push({ id: 'lb1', tanggal: '2026-10-28', tipe: 'Keluar', kategori: KATEGORI_BEBAN_LUAR_BIASA, jumlah: 40000000, status: 'lunas', keterangan: 'Kecelakaan pikup: berobat karyawan & sparepart' })")
    r8 = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final')")
    b8 = next(b for b in r8["baris"] if b["label"].startswith("Beban luar biasa"))
    assert b8["komersial"] == -40000000 and b8["grup"] == "lain" and r8["bebanLuarBiasa"] == 40000000
    assert r8["bebanUsaha"] == r["bebanUsaha"], "bukan beban usaha rutin"
    assert r8["labaBasisKas"] == page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31').labaBersih")
    k8 = page.evaluate("computeKesehatanUsaha('2026-01-01', '2026-12-31', 'final')")
    assert abs(k8["ebitda"] - (k0["ebitda"] - 40000000)) < 1 and abs(k8["ebitdaNormal"] - k0["ebitda"]) < 1
    assert "Beban Luar Biasa (Musibah/Kecelakaan)" not in page.evaluate("KATEGORI_BIAYA")
    page.evaluate("() => renderLabaRugi()")
    assert "EBITDA normal" in page.evaluate("document.getElementById('lr_kesehatanRingkas').textContent")
    print("Skenario 8 (beban luar biasa musibah: di Lain-lain, EBITDA dinormalisasi) OK")

    # --- 9. setoran modal owner: bukan pendapatan, bukan omzet ---
    lr9a = page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31').labaBersih")
    om9a = page.evaluate("omzetDiterimaBulan('2026-11')")
    page.evaluate("() => state.kasUsaha.transactions.push({ id: 'sm1', tanggal: '2026-11-20', tipe: 'Masuk', kategori: KATEGORI_SETORAN_MODAL, jumlah: 22000000, status: 'lunas', keterangan: 'Uang keluarga masuk' })")
    assert page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31').labaBersih") == lr9a
    assert page.evaluate("omzetDiterimaBulan('2026-11')") == om9a
    r9 = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final')")
    assert not any("Setoran Modal" in b["label"] for b in r9["baris"])
    assert "Setoran Modal Owner (Bukan Pendapatan)" not in page.evaluate("KATEGORI_BIAYA")
    page.evaluate("() => renderLabaRugi()")
    assert page.evaluate("document.getElementById('lr_setoranModal').textContent").replace(".", "").endswith("22000000")
    print("Skenario 9 (setoran modal owner: tidak masuk laba & omzet) OK")

    # --- 10. biaya perizinan & sertifikasi (SKK/SBU) = beban usaha terpisah ---
    page.evaluate("() => state.kasUsaha.transactions.push({ id: 'skk1', tanggal: '2026-10-25', tipe: 'Keluar', kategori: 'Biaya Perizinan & Sertifikasi', jumlah: 6900000, status: 'lunas', keterangan: 'SKK untuk SBU' })")
    r10 = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final')")
    b10 = next(b for b in r10["baris"] if b["label"].startswith("Perizinan & sertifikasi"))
    assert b10["komersial"] == -6900000 and b10["grup"] == "bebanUsaha"
    assert "Biaya Perizinan & Sertifikasi" in page.evaluate("KATEGORI_BIAYA")
    assert "Biaya Perizinan & Sertifikasi" in page.evaluate("BIAYA_LAIN_KATEGORI")
    print("Skenario 10 (biaya perizinan & sertifikasi SKK/SBU di Beban Usaha) OK")

    # --- 11. laba rugi per bulan metode penandingan (biaya ikut pendapatan proyek) ---
    page.evaluate("""() => {
      const T = state.kasUsaha.transactions;
      T.push({ id: 'tp1', tanggal: '2026-02-10', tipe: 'Masuk', kategori: 'Pendapatan Jasa', jumlah: 100000000, status: 'lunas', proyekId: 'PX', keterangan: 'termin PX' });
      T.push({ id: 'tp2', tanggal: '2026-03-10', tipe: 'Masuk', kategori: 'Pendapatan Jasa', jumlah: 100000000, status: 'lunas', proyekId: 'PY', keterangan: 'termin PY' });
      T.push({ id: 'tb1', tanggal: '2026-08-30', tipe: 'Keluar', kategori: 'Biaya Bahan', jumlah: 80000000, status: 'lunas', proyekId: 'PX', keterangan: 'material PX diinput belakangan' });
      T.push({ id: 'tb2', tanggal: '2026-08-30', tipe: 'Keluar', kategori: 'Biaya Bahan', jumlah: 20000000, status: 'lunas', proyekId: 'PY', keterangan: 'material PY' });
    }""")
    kas11 = page.evaluate("labaRugiPerBulan('2026', 'final', 'gabungan', 'kas')")
    tan11 = page.evaluate("labaRugiPerBulan('2026', 'final', 'gabungan', 'tanding')")
    for kk in ["pendapatanUsaha", "labaBersih"]:
        assert abs(sum(d[kk] for d in kas11) - sum(d[kk] for d in tan11)) <= 1, kk
    assert abs(sum(d["bebanPokok"] + d["bebanUsaha"] for d in kas11) - sum(d["bebanPokok"] + d["bebanUsaha"] for d in tan11)) <= 1
    # proyek PX (rasio biaya 80%) membuat Februari menanggung biaya pokok lebih besar dari Maret (PY 20%)
    assert tan11[1]["bebanPokok"] > tan11[2]["bebanPokok"], (tan11[1]["bebanPokok"], tan11[2]["bebanPokok"])
    assert tan11[7]["bebanPokok"] < kas11[7]["bebanPokok"], "Agustus tidak lagi menanggung semua material"
    page.evaluate("() => renderLabaRugi()")
    assert page.input_value("#lr_bulananMetode") == "tanding"
    assert "ditandingkan" in page.evaluate("document.getElementById('lr_bulananKet').textContent").lower() or "pembayaran klien" in page.evaluate("document.getElementById('lr_bulananKet').textContent")
    page.select_option("#lr_bulananMetode", "kas")
    assert "Basis kas" in page.evaluate("document.getElementById('lr_bulananKet').textContent")
    assert page.locator("#lr_bulananTable tbody tr").count() == 13
    page.select_option("#lr_bulananMetode", "tanding")
    print("Skenario 11 (laba rugi per bulan metode penandingan: total sama, biaya ikut proyek) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_laba_rugi_rinci")
