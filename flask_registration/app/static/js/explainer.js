/* Step 1u: the explainer video (templates/_explainer.html). A click on a card
   or link [data-explainer] opens the window and plays the video at once, with
   sound and subtitles, from data-start; the click is the choice. Closing with
   the cross, Escape or a click next to the window pauses it and gives the
   focus back to the link. Never autoplay on load. Without JavaScript the link
   opens the mp4 file.
   The subtitles: the active cue as plain text under the video (.gu-video__cue),
   because some browsers draw their own dark bar behind the cues on the video.
   On and off through the player's own subtitles button: the block shows while
   the track is 'showing' (also empty between two cues), else it is hidden. On
   by default the first time the window opens on this page; turned off, it stays
   off when the window opens again. Nothing is stored. On full screen the
   browser's own subtitles show (kit.css); iPhones play full screen in their own
   player, so the class is-fullscreen stands in for :fullscreen there. */
(function () {
  var box = document.getElementById('guExplainer');
  if (!box) return;
  var video = box.querySelector('video');
  var close = box.querySelector('.gu-modal__close');
  var opener = null;
  var cue = box.querySelector('.gu-video__cue');
  var track = video.textTracks && video.textTracks[0];
  var subtitlesSet = false;

  function showCue() {
    if (!cue) return;
    var showing = !!track && track.mode === 'showing';
    var text = [];
    if (showing && track.activeCues) {
      for (var i = 0; i < track.activeCues.length; i++) {
        var c = track.activeCues[i];
        text.push(c.getCueAsHTML ? c.getCueAsHTML().textContent : c.text);
      }
    }
    cue.textContent = text.join(' ');
    cue.hidden = !showing;
  }

  if (track) {
    track.addEventListener('cuechange', showCue);
    video.textTracks.addEventListener('change', showCue);
  }
  function fullscreen(on) { return function () { video.classList.toggle('is-fullscreen', on); }; }
  video.addEventListener('webkitbeginfullscreen', fullscreen(true));
  video.addEventListener('webkitendfullscreen', fullscreen(false));

  function seekAndPlay(start) {
    try { video.currentTime = start; } catch (e) { /* not seekable yet */ }
    var played = video.play();
    if (played && played.catch) played.catch(function () {});
  }

  function open(link) {
    opener = link;
    var start = parseFloat(link.getAttribute('data-start')) || 0;
    video.poster = link.getAttribute('data-poster') || '';
    if (!video.getAttribute('src')) video.src = video.getAttribute('data-src');
    box.hidden = false;
    if (track && !subtitlesSet) { track.mode = 'showing'; subtitlesSet = true; }
    showCue();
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
