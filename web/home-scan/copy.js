// Adds a "Copy" button to every command block of the home scan guide. The result is also announced to screen readers.
(function () {
var live = document.getElementById('copy-status');
function say(msg) { if (live) { live.textContent = ''; setTimeout(function () { live.textContent = msg; }, 50); } }
document.querySelectorAll('.code').forEach(function (box) {
  var pre = box.querySelector('pre');
  if (!pre || !navigator.clipboard) return;
  var b = document.createElement('button');
  b.type = 'button';
  b.className = 'copy';
  b.textContent = 'Copy';
  b.addEventListener('click', function () {
    navigator.clipboard.writeText(pre.innerText.replace(/\n$/, '')).then(function () {
      b.textContent = 'Copied';
      say('Commands copied to the clipboard.');
      setTimeout(function () { b.textContent = 'Copy'; }, 1800);
    }, function () {
      b.textContent = 'Select and copy';
      say('Could not copy. Select the commands and copy them yourself.');
    });
  });
  box.insertBefore(b, pre);
});
})();
