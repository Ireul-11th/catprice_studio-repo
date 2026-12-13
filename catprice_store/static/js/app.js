(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const vnd = n => Number(n).toLocaleString('vi-VN') + 'đ';
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  /* ---------- menu mobile ---------- */
  const menuBtn = $('#menu-btn'), nav = $('#nav');
  menuBtn && menuBtn.addEventListener('click', () => {
    const open = nav.classList.toggle('open');
    menuBtn.setAttribute('aria-expanded', open);
  });

  /* ---------- toast ---------- */
  let toastTimer;
  function toast(msg, isErr) {
    const t = $('#toast'); t.textContent = msg; t.classList.toggle('err', !!isErr); t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 2800);
  }

  /* ---------- giỏ hàng ---------- */
  const drawer = $('#drawer'), overlay = $('#overlay');
  let lastFocus = null;

  function openCart() {
    lastFocus = document.activeElement;
    overlay.hidden = false; requestAnimationFrame(() => overlay.classList.add('show'));
    drawer.classList.add('open'); drawer.setAttribute('aria-hidden', 'false');
    $('#cart-close').focus();
  }
  function closeCart() {
    overlay.classList.remove('show'); drawer.classList.remove('open'); drawer.setAttribute('aria-hidden', 'true');
    setTimeout(() => { overlay.hidden = true; }, 250);
    lastFocus && lastFocus.focus && lastFocus.focus();
  }
  $('#cart-open').addEventListener('click', openCart);
  $('#cart-close').addEventListener('click', closeCart);
  overlay.addEventListener('click', closeCart);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && drawer.classList.contains('open')) closeCart(); });

  function render(cart) {
    const badge = $('#cart-badge');
    badge.textContent = cart.count; badge.hidden = cart.count === 0;
    $('#cart-total').textContent = cart.total_text;
    const body = $('#drawer-body');
    if (!cart.items.length) {
      body.innerHTML = '<div class="cart-empty"><svg viewBox="0 0 40 44" aria-hidden="true"><use href="#paw" width="40" height="44"/></svg><p class="t-title">Giỏ đang trống</p><p class="muted">Chọn một bé mèo hoặc combo để bắt đầu nhé.</p><a class="btn btn-secondary" href="/meo">Xem các bé mèo</a></div>';
      $('#drawer-foot').hidden = true;
    } else {
      $('#drawer-foot').hidden = false;
      body.innerHTML = cart.items.map(it => `
        <div class="cart-item">
          <span class="thumb" style="background:${esc(it.bg)};color:${esc(it.fur)}"><svg viewBox="0 0 40 44" aria-hidden="true"><use href="#paw" width="40" height="44"/></svg></span>
          <div class="grow"><strong>${esc(it.name)}</strong><p class="muted sm">${esc(it.sub)}</p>
            <div class="row-between mt-8">
              ${it.type === 'combo'
                ? `<span class="qty"><button type="button" aria-label="Giảm" data-cart data-type="combo" data-id="${esc(it.id)}" data-op="dec">−</button><span class="num">${it.qty}</span><button type="button" aria-label="Tăng" data-cart data-type="combo" data-id="${esc(it.id)}" data-op="add">+</button></span>`
                : '<span class="muted sm">1 bé</span>'}
              <strong class="price">${vnd(it.price * it.qty)}</strong>
            </div></div>
          <button class="icon-btn" type="button" aria-label="Bỏ ${esc(it.name)} khỏi giỏ" data-cart data-type="${esc(it.type)}" data-id="${esc(it.id)}" data-op="remove">✕</button>
        </div>`).join('');
    }
    renderSummary(cart);
  }

  function renderSummary(cart) {       // khối “Trong giỏ của bạn” ở trang liên hệ
    const box = $('#cart-summary'); if (!box) return;
    box.hidden = cart.items.length === 0;
    $('#cart-summary-list').innerHTML = cart.items.map(it =>
      `<div class="row-between sum-row"><span>${esc(it.name)}${it.qty > 1 ? ' × ' + it.qty : ''}</span><span class="num">${vnd(it.price * it.qty)}</span></div>`).join('');
    $('#cart-summary-total').textContent = cart.total_text;
  }

  async function cartCall(opts) {
    const res = await fetch('/api/cart', opts);
    const j = await res.json();
    if (!res.ok) { toast(j.error || 'Có lỗi xảy ra', true); return null; }
    return j;
  }

  document.addEventListener('click', async e => {
    const b = e.target.closest('[data-cart]'); if (!b || b.disabled) return;
    const { type, id, op } = b.dataset;
    const cart = await cartCall({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type, id, op }) });
    if (!cart) return;
    render(cart); window.CatAnim && CatAnim.bump($('#cart-badge'));
    if (op === 'add') {
      if (type === 'combo' && drawer.classList.contains('open')) return;   // đang chỉnh số lượng
      openCart();
    }
  });
  cartCall({}).then(c => c && render(c));

  /* ---------- bộ lọc danh sách ---------- */
  const form = $('#filters');
  if (form) {
    const range = $('#price-range'), out = $('#price-out');
    range.addEventListener('input', () => { out.textContent = vnd(range.value); });
    form.addEventListener('change', () => form.submit());
    $('#sort-select').addEventListener('change', e => { $('#sort-hidden').value = e.target.value; form.submit(); });
    const tg = $('#filter-toggle'), box = $('#filters-box');
    tg.addEventListener('click', () => { const o = box.classList.toggle('open'); tg.setAttribute('aria-expanded', o); });
  }
})();
