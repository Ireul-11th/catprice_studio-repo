/* ============================================================
   animations.js – CHỖ ĐỂ GẮN ANIMATION CỦA BẠN
   ------------------------------------------------------------
   - CatAnim.reveal : hiện dần các phần tử có class .reveal khi cuộn tới.
   - CatAnim.register('ten', fn) : đăng ký animation của bạn,
     rồi gắn vào HTML bằng  data-anim="ten"  (fn nhận phần tử đó).
   Chỉ animate transform / opacity, tự tắt khi người dùng bật
   "giảm chuyển động" của hệ điều hành.
   ============================================================ */
(function () {
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const registry = {};

  const CatAnim = {
    reduce,
    register(name, fn) { registry[name] = fn; },
    run(root) {
      (root || document).querySelectorAll('[data-anim]').forEach(el => {
        const fn = registry[el.dataset.anim];
        if (fn && !el.dataset.animDone) { el.dataset.animDone = '1'; fn(el); }
      });
    },
    reveal(root) {
      const els = (root || document).querySelectorAll('.reveal:not(.in)');
      if (reduce || !('IntersectionObserver' in window)) { els.forEach(e => e.classList.add('in')); return; }
      const io = new IntersectionObserver(entries => {
        entries.forEach(en => { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } });
      }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
      els.forEach(e => io.observe(e));
    },
    bump(el) {               // nảy nhẹ (dùng cho huy hiệu giỏ hàng)
      if (!el || reduce) return;
      el.classList.remove('bump'); void el.offsetWidth; el.classList.add('bump');
    }
  };

  window.CatAnim = CatAnim;
  document.addEventListener('DOMContentLoaded', () => { CatAnim.reveal(); CatAnim.run(); });
})();
