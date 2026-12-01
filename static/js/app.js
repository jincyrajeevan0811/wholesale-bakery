/* Wholesale Bakery – small progressive-enhancement helpers (no framework). */
(function () {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const toInt = (v) => { const n = parseInt(v, 10); return Number.isFinite(n) && n > 0 ? n : 0; };
  const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const fmt = (n) => Number(n || 0).toLocaleString("en-IN");

  // Sidebar toggle (admin layout on mobile)
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-toggle-nav]")) document.body.classList.toggle("nav-open");
    if (e.target.closest(".scrim")) document.body.classList.remove("nav-open");
    const close = e.target.closest("[data-dismiss]");
    if (close) close.closest(".msg")?.remove();
  });

  // Auto-hide flash messages
  $$(".msg").forEach((m, i) => setTimeout(() => m.remove(), 6000 + i * 800));

  // Confirm before destructive submits: <form data-confirm="Are you sure?">
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) { e.preventDefault(); return; }
    const btn = form.querySelector("[type=submit]:not([data-no-lock])");
    if (btn && !form.dataset.noLock) { setTimeout(() => { btn.disabled = true; btn.classList.add("is-loading"); }, 0); }
  });

  // Date inputs that navigate on change: <input type="date" data-nav-param="date">
  $$("[data-nav-param]").forEach((input) => {
    input.addEventListener("change", () => {
      const url = new URL(window.location.href);
      url.searchParams.set(input.dataset.navParam, input.value);
      url.searchParams.delete("page");
      window.location.href = url.toString();
    });
  });

  // ---------------------------------------------------------------- Delivery live calculator
  const deliveryCalc = $("[data-delivery-calc]");
  if (deliveryCalc) {
    const form = deliveryCalc.closest("form");
    const product = $("[data-calc=product]", form);
    const packets = $("[data-calc=packets]", form);
    const loose = $("[data-calc=loose]", form);
    const update = () => {
      const opt = product?.selectedOptions?.[0];
      const ppp = toInt(opt?.dataset.ppp) || 1;
      const packetRate = parseFloat(opt?.dataset.packetRate || "0");
      const pieceRate = parseFloat(opt?.dataset.pieceRate || "0");
      const p = toInt(packets?.value), l = toInt(loose?.value);
      const total = p * ppp + l;
      $("[data-out=total]", deliveryCalc).textContent = fmt(total);
      $("[data-out=formula]", deliveryCalc).textContent = `${p} pkt × ${ppp} + ${l} loose`;
      const amount = $("[data-out=amount]", deliveryCalc);
      if (amount) amount.textContent = inr(p * packetRate + l * pieceRate);
    };
    [product, packets, loose].forEach((el) => el && el.addEventListener("input", update));
    product && product.addEventListener("change", update);
    update();

    // Quick-add buttons (+1 / +5 packets)
    $$("[data-add-packets]").forEach((b) => b.addEventListener("click", () => {
      packets.value = toInt(packets.value) + toInt(b.dataset.addPackets);
      update();
    }));
  }

  // ---------------------------------------------------------------- Reconciliation live preview
  const recon = $("[data-recon]");
  if (recon) {
    const form = recon.closest("form") || document;
    const ppp = toInt(recon.dataset.ppp) || 1;
    const produced = toInt(recon.dataset.produced);
    const delivered = toInt(recon.dataset.delivered);
    const pieceRate = parseFloat(recon.dataset.pieceRate || "0");
    const field = (n) => $(`[data-calc=${n}]`, form);
    const update = () => {
      const opening = toInt(field("opening")?.value);
      const closing = toInt(field("packets")?.value) * ppp + toInt(field("loose")?.value);
      const damaged = toInt(field("damaged")?.value);
      const expected = opening + produced - delivered;
      const shortage = expected - closing - damaged;
      $("[data-out=opening]").textContent = fmt(opening);
      $("[data-out=expected]").textContent = fmt(expected);
      $("[data-out=closing]").textContent = fmt(closing);
      $("[data-out=shortage]").textContent = fmt(Math.abs(shortage));
      $("[data-out=shortage-value]").textContent = inr(Math.abs(shortage) * pieceRate);
      const box = $("[data-out-box=shortage]");
      box.classList.remove("shortage", "balanced", "surplus");
      const state = shortage > 0 ? "shortage" : shortage < 0 ? "surplus" : "balanced";
      box.classList.add(state);
      $("[data-out=shortage-label]").textContent = state === "shortage" ? "Shortage" : state === "surplus" ? "Surplus" : "Balanced";
    };
    $$("[data-calc]", form).forEach((el) => el.addEventListener("input", update));
    update();
  }

  // ---------------------------------------------------------------- Inline formsets ("add another")
  $$("[data-formset]").forEach((wrap) => {
    const prefix = wrap.dataset.formset;
    const total = $(`#id_${prefix}-TOTAL_FORMS`);
    const tpl = $(`template[data-formset-template="${prefix}"]`);
    const list = $("[data-formset-list]", wrap);
    $("[data-formset-add]", wrap)?.addEventListener("click", () => {
      const index = toInt(total.value);
      list.insertAdjacentHTML("beforeend", tpl.innerHTML.replace(/__prefix__/g, index));
      total.value = index + 1;
    });
  });

  // ---------------------------------------------------------------- Select-all checkboxes
  $$("[data-select-all]").forEach((master) => {
    master.addEventListener("change", () => {
      $$(`[data-select-item="${master.dataset.selectAll}"]`).forEach((c) => { c.checked = master.checked; });
    });
  });

  // Image preview for proof uploads
  $$("input[type=file][accept^='image']").forEach((input) => {
    input.addEventListener("change", () => {
      const file = input.files?.[0];
      let img = input.parentElement.querySelector("img.upload-preview");
      if (!file) { img?.remove(); return; }
      if (!img) { img = document.createElement("img"); img.className = "upload-preview proof-thumb mt-1"; input.after(img); }
      img.src = URL.createObjectURL(file);
    });
  });
})();
