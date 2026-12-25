from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-25): "di invoice saya mau edit dan tambah kenapa
# tidak bisa? ... khususnya maintenance, kalau tagihan tidak bisa di edit
# pasti mengulang invoice yang sebelum2nya". Tabel invoice proyek dulu hanya
# punya Cetak/Kwitansi/Foto/Hapus. Sekarang ada ✏️ Edit & 📋 Salin. Diuji:
# 1. Edit Invoice Pekerjaan: modal terisi rincian lama; tambah baris baru ->
#    nomor/status tetap, total = subtotal + PPh, cetakan memuat baris baru.
# 2. Salin Invoice Pekerjaan: invoice BARU bernomor baru, rincian tersalin,
#    status draft, foto tidak ikut; invoice lama tidak berubah.
# 3. Edit invoice biasa (termin/manual): tanggal/keterangan/jumlah berubah.
# 4. Invoice biasa -> "Tambah Rincian": jadi invoice berrincian (baris 1 =
#    tagihan lama, PPh 0) + baris tambahan; nomor tetap.
# 5. Invoice DIBAYAR yang diedit: Kas Masuk tertaut ikut berubah; Termin
#    Diterima proyek & saldo Kas selaras; batal di konfirmasi -> tidak ada
#    yang berubah.
# 6. Invoice addendum lama tanpa inv.pph: dibuka untuk edit tanpa diubah ->
#    total TIDAK berubah (persen PPh dihitung balik).
# 7. Invoice termin kontrak: tombol "Tambah Rincian" disembunyikan.

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors, dialogs, respons = [], [], []
    def on_dialog(d):
        dialogs.append(d.message[:200])
        aksi = respons.pop(0) if respons else "accept"
        (d.dismiss if aksi == "dismiss" else d.accept)()
    page.on("dialog", on_dialog)
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.goto("http://localhost:8939/index.html")
    page.wait_for_timeout(1200)
    page.evaluate("window.print = () => document.body.classList.remove('printing-quote')")

    page.evaluate("""() => {
      state.proyek.push({ id: 'p-mnt', nama: 'Maintenance AC Kantor', klien: 'PT Contoh', lokasi: 'Semarang',
        nilaiKontrak: 0, tipe: 'maintenance', status: 'berjalan', tanggalMulai: '2026-11-01',
        rencanaTermin: [{ id: 'rt1', label: 'Termin 1', nilai: 1000000, invoiceId: 'inv-termin' }],
        bap: [], dokumen: [], karyawanIds: [], subkontraktor: [], belanjaMaterial: [],
        invoices: [
          { id: 'inv-pek', nomor: '010/MC-INV/XI/2026', tanggal: '2026-11-30', keterangan: 'Tagihan maintenance AC — November',
            jumlah: 1005000, status: 'terkirim', tanggalBayar: '', jenis: 'pekerjaan', pph: 0.5,
            addendumItems: [{ uraian: 'Servis AC 1 PK', spesifikasi: 'cuci + cek freon', volume: 4, satuan: 'unit', hargaSatuan: 250000, acuanNomor: '' }],
            foto: [{ dataUrl: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=', caption: 'bukti' }] },
          { id: 'inv-man', nomor: '011/MC-INV/XI/2026', tanggal: '2026-11-15', keterangan: 'Tagihan servis', jumlah: 500000, status: 'draft', tanggalBayar: '' },
          { id: 'inv-termin', nomor: '012/MC-INV/XI/2026', tanggal: '2026-11-10', keterangan: 'Termin 1', jumlah: 1000000, status: 'draft', tanggalBayar: '' },
          { id: 'inv-add', nomor: '013/MC-INV/XI/2026', tanggal: '2026-11-20', keterangan: 'Addendum lama', jumlah: 2020000, status: 'draft', tanggalBayar: '',
            addendumItems: [{ uraian: 'Tambah titik lampu', volume: 2, satuan: 'titik', hargaSatuan: 1000000 }] }
        ] });
      saveState(); showPage('proyek'); showProyekDetail('p-mnt');
    }""")
    page.wait_for_timeout(300)
    inv = lambda i: page.evaluate(f"JSON.parse(JSON.stringify(state.proyek.find(x => x.id === 'p-mnt').invoices.find(v => v.id === '{i}') || null))")
    jumlah_invoice = lambda: page.evaluate("state.proyek.find(x => x.id === 'p-mnt').invoices.length")
    assert page.locator("[data-edit-invoice='inv-pek']").count() == 1 and page.locator("[data-salin-invoice='inv-pek']").count() == 1, "tombol edit & salin harus ada"

    # --- 1. Edit Invoice Pekerjaan + tambah baris ---
    page.click("[data-edit-invoice='inv-pek']")
    page.wait_for_timeout(150)
    assert page.evaluate("document.getElementById('invp_judul').textContent") == "Edit Invoice 010/MC-INV/XI/2026"
    baris = page.locator("#invp_itemsTable tbody tr")
    assert baris.count() == 1 and baris.nth(0).locator(".invp-uraian").input_value() == "Servis AC 1 PK"
    assert baris.nth(0).locator(".invp-harga").input_value() == "250.000"
    assert page.evaluate("document.getElementById('invp_pph').value") == "0.5"
    page.click("#invp_addRowBtn")
    baris.nth(1).locator(".invp-uraian").fill("Ganti kapasitor AC")
    baris.nth(1).locator(".invp-vol").fill("1")
    baris.nth(1).locator(".invp-satuan").fill("pcs")
    baris.nth(1).locator(".invp-harga").fill("200000")
    page.click("#invp_submitBtn")
    page.wait_for_timeout(200)
    x = inv("inv-pek")
    assert x["nomor"] == "010/MC-INV/XI/2026" and x["status"] == "terkirim", x
    assert len(x["addendumItems"]) == 2 and x["addendumItems"][1]["uraian"] == "Ganti kapasitor AC", x
    assert x["jumlah"] == 1200000 + 6000, x["jumlah"]
    assert len(x["foto"]) == 1, "foto lama tetap ada"
    assert "Ganti kapasitor AC" in page.evaluate("document.getElementById('printArea').innerHTML")
    assert jumlah_invoice() == 4, "edit tidak boleh membuat invoice baru"
    print("Skenario 1 (edit Invoice Pekerjaan + tambah baris, nomor & status tetap) OK")

    # --- 2. Salin jadi invoice baru ---
    page.click("[data-salin-invoice='inv-pek']")
    page.wait_for_timeout(150)
    assert page.locator("#invp_itemsTable tbody tr").count() == 2
    page.fill("#invp_keterangan", "Tagihan maintenance AC — Desember")
    page.click("#invp_submitBtn")
    page.wait_for_timeout(200)
    assert jumlah_invoice() == 5
    baru = page.evaluate("JSON.parse(JSON.stringify(state.proyek.find(x => x.id === 'p-mnt').invoices.slice(-1)[0]))")
    assert baru["nomor"] != "010/MC-INV/XI/2026" and baru["status"] == "draft" and baru["jenis"] == "pekerjaan", baru
    assert baru["jumlah"] == 1206000 and len(baru["addendumItems"]) == 2 and baru["foto"] == [], baru
    assert baru["keterangan"] == "Tagihan maintenance AC — Desember"
    assert inv("inv-pek")["keterangan"] == "Tagihan maintenance AC — November", "invoice lama tidak berubah"
    print("Skenario 2 (salin jadi invoice baru bernomor baru, rincian tersalin) OK")

    # --- 3. Edit invoice biasa ---
    page.click("[data-edit-invoice='inv-man']")
    page.wait_for_timeout(150)
    assert page.evaluate("document.getElementById('invEditModal').classList.contains('open')")
    assert page.input_value("#inve_jumlah") == "500.000"
    page.fill("#inve_keterangan", "Tagihan servis pompa")
    page.fill("#inve_jumlah", "750000")
    page.click("#inve_submitBtn")
    page.wait_for_timeout(150)
    x = inv("inv-man")
    assert x["keterangan"] == "Tagihan servis pompa" and x["jumlah"] == 750000 and x["nomor"] == "011/MC-INV/XI/2026", x
    print("Skenario 3 (edit invoice biasa) OK")

    # --- 4. Invoice biasa -> tambah rincian ---
    page.click("[data-edit-invoice='inv-man']")
    page.wait_for_timeout(150)
    assert page.is_visible("#inve_rincianBtn")
    page.click("#inve_rincianBtn")
    page.wait_for_timeout(150)
    assert page.evaluate("document.getElementById('invPekerjaanModal').classList.contains('open')")
    baris = page.locator("#invp_itemsTable tbody tr")
    assert baris.count() == 1 and baris.nth(0).locator(".invp-harga").input_value() == "750.000"
    assert page.evaluate("document.getElementById('invp_pph').value") == "0"
    page.click("#invp_addRowBtn")
    baris.nth(1).locator(".invp-uraian").fill("Ganti seal pompa")
    baris.nth(1).locator(".invp-harga").fill("150000")
    page.click("#invp_submitBtn")
    page.wait_for_timeout(200)
    x = inv("inv-man")
    assert x["nomor"] == "011/MC-INV/XI/2026" and x["jumlah"] == 900000 and x["jenis"] == "pekerjaan" and len(x["addendumItems"]) == 2, x
    assert jumlah_invoice() == 5
    print("Skenario 4 (invoice biasa jadi berrincian, nomor tetap) OK")

    # --- 5. Invoice dibayar diedit -> Kas ikut ---
    page.evaluate("""() => {
      const sel = document.querySelector("select.inv-status[data-id='inv-pek']");
      sel.value = 'dibayar'; sel.dispatchEvent(new Event('change', { bubbles: true }));
    }""")
    page.wait_for_timeout(200)
    kas = lambda: page.evaluate("(state.kasUsaha.transactions.find(t => t.sumberInvoiceId === 'inv-pek') || {}).jumlah")
    termin = lambda: page.evaluate("projectCalc(state.proyek.find(x => x.id === 'p-mnt')).terminDiterima")
    assert kas() == 1206000 and termin() == 1206000
    saldo0 = page.evaluate("kasSummary('kasUsaha').saldoAkhir")
    # batal di konfirmasi -> tidak berubah
    page.click("[data-edit-invoice='inv-pek']")
    page.wait_for_timeout(150)
    page.locator("#invp_itemsTable tbody tr").nth(1).locator(".invp-vol").fill("2")
    respons.append("dismiss")
    page.click("#invp_submitBtn")
    page.wait_for_timeout(150)
    assert inv("inv-pek")["jumlah"] == 1206000 and kas() == 1206000, "batal -> tidak berubah"
    assert page.evaluate("document.getElementById('invPekerjaanModal').classList.contains('open')"), "modal tetap terbuka setelah batal"
    respons.append("accept")
    page.click("#invp_submitBtn")
    page.wait_for_timeout(200)
    assert inv("inv-pek")["jumlah"] == 1407000, inv("inv-pek")["jumlah"]
    assert kas() == 1407000 and termin() == 1407000
    assert page.evaluate("kasSummary('kasUsaha').saldoAkhir") == saldo0 + 201000
    assert any("ikut diubah" in d for d in dialogs)
    print("Skenario 5 (invoice dibayar diedit: Kas, Termin, saldo ikut; batal aman) OK")

    # --- 6. Addendum lama tanpa pph: total tidak berubah sendiri ---
    # (heal PPh saat render biasanya sudah mengisi inv.pph; di sini disimulasikan
    #  data yang belum ter-heal supaya jalur hitung-balik ikut teruji)
    page.evaluate("""() => { const v = state.proyek.find(x => x.id === 'p-mnt').invoices.find(i => i.id === 'inv-add');
      delete v.pph; v.jumlah = 2020000; }""")
    page.click("[data-edit-invoice='inv-add']")
    page.wait_for_timeout(150)
    assert page.evaluate("document.getElementById('invp_pph').value") == "1"
    page.click("#invp_submitBtn")
    page.wait_for_timeout(200)
    x = inv("inv-add")
    assert x["jumlah"] == 2020000 and "jenis" not in x, x
    print("Skenario 6 (addendum lama: total tidak berubah, format addendum tetap) OK")

    # --- 7. Termin kontrak: tanpa tombol rincian ---
    page.click("[data-edit-invoice='inv-termin']")
    page.wait_for_timeout(150)
    assert not page.is_visible("#inve_rincianBtn")
    page.evaluate("closeModals()")
    print("Skenario 7 (invoice termin tidak diubah jadi berrincian) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_invoice_edit_salin")
