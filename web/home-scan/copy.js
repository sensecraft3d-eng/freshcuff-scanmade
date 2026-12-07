// Adds a "Copy" button to every command block of the home scan guide.
document.querySelectorAll('.code').forEach(function (box) {
  var pre = box.querySelector('pre');
  if (!pre || !navigator.clipboard) return;
  var b = document.createElement('button');
  b.type = 'button';
  b.className = 'copy';
  b.textContent = 'Copy';
  b.setAttribute('aria-label', 'Copy these commands');
  b.addEventListener('click', function () {
    navigator.clipboard.writeText(pre.innerText.replace(/\n$/, '')).then(function () {
      b.textContent = 'Copied';
      setTimeout(function () { b.textContent = 'Copy'; }, 1800);
    }, function () {
      b.textContent = 'Select and copy';
    });
  });
  box.appendChild(b);
});
