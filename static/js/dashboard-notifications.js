document.addEventListener('DOMContentLoaded', function () {
  var status = document.getElementById('dashboard-live-status');
  var container = document.getElementById('dashboard-notification-content');
  if (!status || !container) {
    return;
  }

  var endpoint = container.getAttribute('data-refresh-url');
  if (!endpoint) {
    return;
  }

  function refreshNotifications() {
    fetch(endpoint, {
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {'X-Requested-With': 'XMLHttpRequest'}
    })
      .then(function (response) {
        if (!response.ok) {
          throw new Error('Notification refresh failed with status ' + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        if (typeof data.html !== 'string') {
          throw new Error('Notification response was incomplete.');
        }
        if (container.outerHTML !== data.html) {
          container.outerHTML = data.html;
          container = document.getElementById('dashboard-notification-content');
        }
        status.textContent = 'Live updates are on. Checked just now.';
      })
      .catch(function () {
        status.textContent = 'Live updates unavailable. Refresh this page to check orders.';
      });
  }

  window.setInterval(refreshNotifications, 15000);
});
