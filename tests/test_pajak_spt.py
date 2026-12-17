from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-17): bingung urusan pajak -- butuh rekap untuk
# SPT Tahunan (badan CV 1771 + pribadi Owner 1770) dengan rezim PPh Final
# UMKM 0,5%, dan fondasi faktur pajak (NPWP, peringatan batas PKP 4,8 M).
# Tab baru "Pajak & SPT Tahunan" di Laporan Keuangan. Yang diuji (tahun uji
# 2025 agar tidak tercampur data seed 2026):
# 1. Rekap bulanan: omzet DITERIMA (kategori Pendapatan*) per masa ->
#    PPh 0,5% terutang; pencairan pinjaman bank TIDAK dihitung omzet;
#    status "Belum setor".
# 2. Tombol 💸: catat setoran (prompt default = sisa terutang) -> Kas
#    Keluar kategori "Pajak PPh Final" bertaut pajakMasa; status Disetor.
# 3. Ringkasan SPT badan: NPWP, peredaran bruto, PPh terutang/disetor,
#    posisi neraca 31 Des; panduan menyebut 1771.
# 4. Ringkasan pribadi: prive Owner setahun; panduan menyebut 1770 dan
#    bukan objek pajak.
# 5. Peringatan PKP: omzet > 4,8 M -> warning MELEBIHI tampil.
# 6. Cetak Rekap Pajak Tahunan memuat tabel masa + total.

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    dialogs = []
    def on_dialog(d):
        dialogs.append(f"{d.type}:{d.message[:200]}")
        # prompt: terima nilai default (sisa terutang) persis seperti user menekan OK
        d.accept(d.default_value if d.type == "prompt" else None)
    page.on("dialog", on_dialog)
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.goto("http://localhost:8939/index.html")
    page.wait_for_timeout(1200)

    page.evaluate("""
      () => {
        state.npwp = "12.345.678.9-012.000";
        state.npwpOwner = "98.765.432.1-012.000";
        state.kasUsaha.transactions.push(
          { id: 'px-1', tipe: 'Masuk', status: 'lunas', tanggal: '2025-02-10', jumlah: 100000000,
            kategori: 'Pendapatan Jasa', keterangan: 'Termin proyek A' },
          { id: 'px-2', tipe: 'Masuk', status: 'lunas', tanggal: '2025-03-05', jumlah: 50000000,
            kategori: 'Pendapatan Sewa Aset', keterangan: 'Sewa scaffolding' },
          // BUKAN omzet: pencairan pinjaman bank
          { id: 'px-3', tipe: 'Masuk', status: 'lunas', tanggal: '2025-02-20', jumlah: 20000000,
            kategori: 'Pencairan Pinjaman Bank', keterangan: 'Pencairan KUR', sumberPinjamanId: 'pb-x' }
        );
        state.kasPribadi.transactions.push(
          { id: 'pv-1', tipe: 'Masuk', tanggal: '2025-06-01', jumlah: 60000000,
            kategori: 'Prive/Gaji Owner', keterangan: 'Prive semester 1' }
        );
        saveState();
        showPage('laporan');
        showSubtab('lk', 'pajak');
        document.getElementById('spt_tahun').value = '2025';
        renderPajakSpt();
      }
    """)
    page.wait_for_timeout(300)

    # ===== 1. Rekap bulanan =====
    tabel = page.evaluate("document.querySelector('#spt_bulanTable tbody').textContent")
    assert "Rp 100.000.000" in tabel and "Rp 500.000" in tabel, f"Feb: omzet 100jt, terutang 500rb: {tabel[:300]}"
    assert "Rp 50.000.000" in tabel and "Rp 250.000" in tabel, "Mar: omzet 50jt, terutang 250rb"
    assert "Rp 120.000.000" not in tabel, "pencairan pinjaman TIDAK boleh dihitung omzet"
    assert "Rp 150.000.000" in tabel and "Rp 750.000" in tabel, "total omzet 150jt, total terutang 750rb"
    assert "Belum setor" in tabel, "status belum setor tampil"
    print("Skenario 1 (rekap omzet bulanan + PPh 0,5%; pinjaman tak terhitung omzet) OK")

    # ===== 2. Catat setoran Feb via 💸 (prompt default = 500rb) =====
    page.evaluate("document.querySelector('[data-setor-pph=\"2025-02\"]').click()")
    page.wait_for_timeout(400)
    assert any("prompt" in d and "Februari 2025" in d for d in dialogs), f"prompt setor tampil: {dialogs}"
    txn = page.evaluate("state.kasUsaha.transactions.find(t=>t.kategori==='Pajak PPh Final')")
    assert txn and txn["jumlah"] == 500000 and txn["pajakMasa"] == "2025-02" and txn["tipe"] == "Keluar", f"txn setor salah: {txn}"
    tabel = page.evaluate("document.querySelector('#spt_bulanTable tbody').textContent")
    assert "Disetor" in tabel, "status Feb jadi Disetor"
    assert page.evaluate("!document.querySelector('[data-setor-pph=\"2025-02\"]')"), "tombol setor Feb hilang setelah lunas"
    print("Skenario 2 (setor 💸 -> Kas Keluar Pajak PPh Final bertaut masa) OK")

    # ===== 3. Ringkasan badan =====
    badan = page.evaluate("document.getElementById('spt_badanRows').textContent")
    assert "12.345.678.9-012.000" in badan and "Rp 150.000.000" in badan and "Rp 750.000" in badan and "Rp 500.000" in badan, f"ringkasan badan: {badan[:300]}"
    assert "Rp 250.000" in badan, "kurang setor 250rb tampil"
    panduan = page.evaluate("document.getElementById('spt_badanPanduan').textContent")
    assert "1771" in panduan and "Lampiran 1771-IV" in panduan and "4 tahun pajak" in panduan, "panduan 1771 lengkap"
    print("Skenario 3 (ringkasan & panduan SPT badan 1771) OK")

    # ===== 4. Ringkasan pribadi =====
    pribadi = page.evaluate("document.getElementById('spt_pribadiRows').textContent")
    assert "98.765.432.1-012.000" in pribadi and "Rp 60.000.000" in pribadi, f"prive owner tampil: {pribadi[:200]}"
    panduan_p = page.evaluate("document.getElementById('spt_pribadiPanduan').textContent")
    assert "1770" in panduan_p and "BUKAN objek PPh" in panduan_p, "panduan 1770 + bukan objek pajak"
    print("Skenario 4 (ringkasan & panduan SPT pribadi 1770) OK")

    # ===== 5. Peringatan PKP > 4,8 M =====
    page.evaluate("""
      () => {
        state.kasUsaha.transactions.push({ id: 'px-big', tipe: 'Masuk', status: 'lunas', tanggal: '2025-08-01',
          jumlah: 4800000000, kategori: 'Pendapatan Jasa', keterangan: 'Proyek besar' });
        renderPajakSpt();
      }
    """)
    warning = page.evaluate("document.getElementById('spt_pkpWarning').textContent")
    assert "MELEBIHI" in warning and "4,8" in warning and "PKP" in warning, f"warning PKP: {warning[:200]}"
    page.evaluate("state.kasUsaha.transactions = state.kasUsaha.transactions.filter(t=>t.id!=='px-big'); renderPajakSpt();")
    assert page.evaluate("document.getElementById('spt_pkpWarning').style.display") == "none", "warning hilang lagi"
    print("Skenario 5 (peringatan batas PKP 4,8 M) OK")

    # ===== 6. Cetak rekap tahunan =====
    html = page.evaluate("buildRekapPajakTahunanPrintHtml('2025')")
    assert "REKAP PAJAK TAHUNAN" in html and "Februari" in html and "Rp 150.000.000" in html and "Rp 750.000" in html, "cetakan rekap lengkap"
    assert "12.345.678.9-012.000" in html, "NPWP ikut tercetak"
    print("Skenario 6 (cetak Rekap Pajak Tahunan berkop + NPWP) OK")

    js_errors = [e for e in errors if "favicon" not in e and "Failed to load resource" not in e]
    assert not js_errors, f"Error JS: {js_errors}"
    print()
    print("SEMUA SKENARIO PASS (6 skenario)")
    browser.close()
