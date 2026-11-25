document.addEventListener('DOMContentLoaded', function () {
  const toggle = document.getElementById('sidebarToggle');
  const sidebar = document.getElementById('sidebar');
  if (toggle && sidebar) {
    const setOpen = function (on) {
      sidebar.classList.toggle('show', on);
      document.documentElement.classList.toggle('drawer-open', on);
      toggle.setAttribute('aria-expanded', on ? 'true' : 'false');
    };
    toggle.addEventListener('click', function (e) {
      e.stopPropagation();
      setOpen(!sidebar.classList.contains('show'));
    });
    document.addEventListener('click', function (e) {
      if (!sidebar.classList.contains('show')) return;
      if (!sidebar.contains(e.target) || (e.target.closest && e.target.closest('#sidebarClose'))) { setOpen(false); if (!sidebar.contains(e.target)) { e.preventDefault(); e.stopPropagation(); } }
    }, true);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setOpen(false); });
  }

  // Auto-dismiss alerts after 5 seconds
  document.querySelectorAll('.alert.alert-dismissible').forEach(function (alert) {
    setTimeout(function () {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
      if (bsAlert) bsAlert.close();
    }, 5000);
  });
});
