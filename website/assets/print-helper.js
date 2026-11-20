document.addEventListener('DOMContentLoaded', function () {
  var btn = document.getElementById('printDocBtn');
  if (btn) {
    btn.addEventListener('click', function () {
      window.print();
    });
  }
});
