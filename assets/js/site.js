(() => {
  'use strict';

  // Accessible mobile navigation drawer with keyboard focus trap
  const navToggle = document.getElementById('navToggle');
  const mobileDrawer = document.getElementById('mobileDrawer');

  function getDrawerFocusables() {
    if (!navToggle || !mobileDrawer) return [];
    const links = Array.from(
      mobileDrawer.querySelectorAll('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])')
    );
    return [navToggle, ...links];
  }

  function isDrawerOpen() {
    return Boolean(navToggle && mobileDrawer && navToggle.getAttribute('aria-expanded') === 'true');
  }

  function setDrawerOpen(open) {
    if (!navToggle || !mobileDrawer) return;
    navToggle.setAttribute('aria-expanded', String(open));
    navToggle.setAttribute('aria-label', open ? 'Close navigation menu' : 'Open navigation menu');
    mobileDrawer.hidden = !open;
  }

  if (navToggle && mobileDrawer) {
    navToggle.addEventListener('click', () => {
      setDrawerOpen(!isDrawerOpen());
    });

    document.addEventListener('keydown', (event) => {
      if (!isDrawerOpen()) return;

      if (event.key === 'Escape') {
        event.preventDefault();
        setDrawerOpen(false);
        navToggle.focus();
        return;
      }

      if (event.key === 'Tab') {
        const focusables = getDrawerFocusables();
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement;

        if (event.shiftKey) {
          if (active === first || !focusables.includes(active)) {
            event.preventDefault();
            last.focus();
          }
        } else if (active === last || !focusables.includes(active)) {
          event.preventDefault();
          first.focus();
        }
      }
    });

    mobileDrawer.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', () => setDrawerOpen(false));
    });

    window.addEventListener('resize', () => {
      if (window.innerWidth > 1000 && isDrawerOpen()) {
        setDrawerOpen(false);
      }
    });
  }

  // Homepage showcase tab switcher
  const stageCard = document.getElementById('heroStageCard');
  const stageTabs = Array.from(document.querySelectorAll('.stage-tab[data-shot]'));
  const stageImg = document.getElementById('heroStageImg');
  const stageTitle = document.getElementById('heroStageTitle');
  const stageDesc = document.getElementById('heroStageDesc');
  const stageLink = document.getElementById('heroStageLink');

  function activateStageTab(tab) {
    stageTabs.forEach((btn) => {
      const active = btn === tab;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', String(active));
      btn.setAttribute('tabindex', active ? '0' : '-1');
    });
    if (stageCard && tab.dataset.theme) {
      stageCard.className = `stage-card ${tab.dataset.theme}`;
    }
    if (stageImg) {
      stageImg.src = tab.dataset.shot || '';
      stageImg.alt = tab.dataset.alt || '';
    }
    if (stageTitle) stageTitle.textContent = tab.dataset.title || '';
    if (stageDesc) stageDesc.textContent = tab.dataset.desc || '';
    if (stageLink) {
      stageLink.href = tab.dataset.href || '/';
      stageLink.textContent = tab.dataset.cta || 'Open Product Page';
    }
  }

  if (stageTabs.length > 0) {
    stageTabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => activateStageTab(tab));
      tab.addEventListener('keydown', (event) => {
        if (event.key === 'ArrowRight') {
          event.preventDefault();
          const next = stageTabs[(idx + 1) % stageTabs.length];
          activateStageTab(next);
          next.focus();
        } else if (event.key === 'ArrowLeft') {
          event.preventDefault();
          const prev = stageTabs[(idx - 1 + stageTabs.length) % stageTabs.length];
          activateStageTab(prev);
          prev.focus();
        }
      });
    });
  }

  // Category filter buttons (Homepage catalog & Guides index)
  document.querySelectorAll('[data-filter-group]').forEach((group) => {
    const targetId = group.getAttribute('data-filter-group');
    const container = targetId ? document.getElementById(targetId) : null;
    if (!container) return;

    const buttons = Array.from(group.querySelectorAll('[data-filter]'));
    const items = Array.from(container.querySelectorAll('[data-cat]'));

    function applyFilter(value) {
      buttons.forEach((btn) => {
        const active = btn.getAttribute('data-filter') === value;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', String(active));
      });
      const visible = [];
      items.forEach((item) => {
        const match = value === 'all' || item.getAttribute('data-cat') === value;
        item.hidden = !match;
        item.classList.remove('is-tail');
        if (match) visible.push(item);
      });
      if (container.classList.contains('product-grid') && visible.length % 2 === 1) {
        visible[visible.length - 1].classList.add('is-tail');
      }
    }

    buttons.forEach((btn) => {
      btn.addEventListener('click', () => applyFilter(btn.getAttribute('data-filter') || 'all'));
    });
  });

  // Copy-to-clipboard buttons for command/code blocks
  document.querySelectorAll('.copy-btn[data-copy-target]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const targetId = btn.getAttribute('data-copy-target');
      const target = targetId ? document.getElementById(targetId) : null;
      if (!target) return;
      const text = target.textContent || '';
      try {
        await navigator.clipboard.writeText(text.trim());
        const prev = btn.textContent;
        btn.textContent = 'Copied';
        setTimeout(() => {
          btn.textContent = prev;
        }, 1600);
      } catch (_err) {
        btn.textContent = 'Select to copy';
      }
    });
  });
})();
