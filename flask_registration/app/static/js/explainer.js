/* Step 1u: the explainer video (templates/_explainer.html). A click on a card
   or link [data-explainer] opens the window and plays the video at once, with
   sound and subtitles, from data-start; the click is the choice. Closing with
   the cross, Escape or a click next to the window pauses it and gives the
   focus back to the link. Never autoplay on load. Without JavaScript the link
   opens the mp4 file. */
(function () {
  var box = document.getElementById('guExplainer');
  if (!box) return;
  var video = box.querySelector('video');
  var close = box.querySelector('.gu-modal__close');
  var opener = null;

  function seekAndPlay(start) {
    try { video.currentTime = start; } catch (e) { /* not seekable yet */ }
    if (video.textTracks && video.textTracks[0]) video.textTracks[0].mode = 'showing';
    var played = video.play();
    if (played && played.catch) played.catch(function () {});
  }

  function open(link) {
    opener = link;
    var start = parseFloat(link.getAttribute('data-start')) || 0;
    video.poster = link.getAttribute('data-poster') || '';
    if (!video.getAttribute('src')) video.src = video.getAttribute('data-src');
    box.hidden = false;
    close.focus();
    if (video.readyState >= 1) {
      seekAndPlay(start);
    } else {
      video.addEventListener('loadedmetadata', function once() {
        video.removeEventListener('loadedmetadata', once);
        seekAndPlay(start);
      });
      video.play().catch(function () {});
    }
  }

  function shut() {
    if (box.hidden) return;
    video.pause();
    box.hidden = true;
    if (opener) opener.focus();
  }

  document.addEventListener('click', function (e) {
    var link = e.target.closest && e.target.closest('[data-explainer]');
    if (!link) return;
    e.preventDefault();
    open(link);
  });
  close.addEventListener('click', shut);
  box.addEventListener('click', function (e) { if (e.target === box) shut(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') shut(); });
})();
