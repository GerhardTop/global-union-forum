/* Step 1u: the explainer video (templates/_explainer.html). A click on a card
   or link [data-explainer] opens the window and plays the video at once, with
   sound and subtitles, from data-start; the click is the choice. Closing with
   the cross, Escape or a click next to the window pauses it and gives the
   focus back to the link. Never autoplay on load. Without JavaScript the link
   opens the mp4 file.
   A page can have more than one video, each with its own window
   (#guExplainer-<name>): data-explainer="<name>" opens it,
   without a name guExplainer. The choice for subtitles counts for all of them.
   The subtitles: the active cue as plain text under the video (.gu-video__cue),
   because some browsers draw their own dark bar behind the cues on the video.
   On and off through the player's own subtitles button: the block shows while
   the track is 'showing' (also empty between two cues), else it is hidden. On
   by default the first time the window opens on this page; turned off, it stays
   off when the window opens again. Nothing is stored. On full screen the
   browser's own subtitles show (kit.css); iPhones play full screen in their own
   player, so the class is-fullscreen stands in for :fullscreen there, on only
   while webkitPresentationMode is 'fullscreen'.
   The written-out text: the small button at the top shows or hides it under
   the video and scrolls it into view within the window; closing the window
   folds it again.
   No picture in picture (disablepictureinpicture). iOS can still float the
   video after full screen. WebKit ignores webkitSetPresentationMode while a
   change of mode runs (HTMLVideoElement::webkitSetPresentationMode), and
   webkitpresentationmodechanged comes at the start of that change; the change
   is over when enterpictureinpicture comes. So: try at once, then at about 300,
   800, 1500 and 3000 ms, at most five tries each time it starts floating, and
   enterpictureinpicture brings the next try forward. Stop as soon as it no
   longer floats. If it played when it started floating, it plays on after.
   Closing the window always stops the video; the tries go on. */
(function () {
  var subtitles = true;                // the reader's choice on this page, for every window
  var windows = {};                    // id -> its open()

  function setup(box) {
    var video = box.querySelector('video');
    var close = box.querySelector('.gu-modal__close');
    var opener = null;
    var cue = box.querySelector('.gu-video__cue');
    var track = video.textTracks && video.textTracks[0];
    var modal = box.querySelector('.gu-modal');
    var textBtn = box.querySelector('.gu-video__textbtn');
    var text = box.querySelector('.gu-video__transcript');
    var RETRY_AT = [0, 300, 800, 1500, 3000];
    var tries = 0, retryTimer = null, floatStart = 0, playOn = false;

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
    // The real state where the browser has it (iOS), else what the event says.
    function fullscreen(on) {
      return function () {
        var mode = video.webkitPresentationMode;
        video.classList.toggle('is-fullscreen', typeof mode === 'string' ? mode === 'fullscreen' : on);
      };
    }
    video.addEventListener('webkitbeginfullscreen', fullscreen(true));
    video.addEventListener('webkitendfullscreen', fullscreen(false));

    function floating() {
      return video.webkitPresentationMode === 'picture-in-picture' || document.pictureInPictureElement === video;
    }
    function setInline() {
      if (video.webkitPresentationMode === 'picture-in-picture' && typeof video.webkitSetPresentationMode === 'function') {
        try { video.webkitSetPresentationMode('inline'); } catch (e) { /* the browser keeps it */ }
      }
      if (document.pictureInPictureElement === video && typeof document.exitPictureInPicture === 'function') {
        document.exitPictureInPicture().catch(function () {});
      }
    }
    // One try; the next one waits until its moment, never more than five.
    function tryInline() {
      clearTimeout(retryTimer); retryTimer = null;
      if (!floating()) { if (tries) stoppedFloating(); return; }
      tries++;
      setInline();
      if (tries < RETRY_AT.length) {
        retryTimer = setTimeout(tryInline, Math.max(0, floatStart + RETRY_AT[tries] - Date.now()));
      }
    }
    // settled: enterpictureinpicture, the change of mode is over; a running series then tries now.
    function startedFloating(settled) {
      if (tries) {                       // a series runs: never a second one
        if (settled === true && retryTimer) tryInline();
        return;
      }
      floatStart = Date.now();
      playOn = !video.paused && !box.hidden;
      tryInline();
    }
    function stoppedFloating() {
      clearTimeout(retryTimer); retryTimer = null;
      tries = 0;
      var again = playOn && !box.hidden && video.paused;
      playOn = false;
      if (again) { var p = video.play(); if (p && p.catch) p.catch(function () {}); }
    }
    video.addEventListener('webkitpresentationmodechanged', function () {
      var mode = video.webkitPresentationMode;
      video.classList.toggle('is-fullscreen', mode === 'fullscreen');
      if (mode === 'picture-in-picture') startedFloating(false);
      else stoppedFloating();
    });
    video.addEventListener('enterpictureinpicture', function () { startedFloating(true); });
    video.addEventListener('leavepictureinpicture', function () { if (!floating()) stoppedFloating(); });

    function showText(on) {
      if (!text || !textBtn) return;
      text.hidden = !on;
      textBtn.setAttribute('aria-expanded', on ? 'true' : 'false');
      if (!on) return;
      var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      var row = box.querySelector('.gu-video__top');
      var top = text.offsetTop - (row ? row.offsetHeight : 0) - 12;   // the first line not behind the top row
      if (modal.scrollTo) modal.scrollTo({ top: top, behavior: still ? 'auto' : 'smooth' });
      else modal.scrollTop = top;
    }
    if (textBtn) textBtn.addEventListener('click', function () { showText(text.hidden); });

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
      if (track && subtitles !== (track.mode === 'showing')) track.mode = subtitles ? 'showing' : 'disabled';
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
      playOn = false;
      if (track) subtitles = track.mode === 'showing';
      video.pause();
      if (floating() && !tries) setInline();   // a running series goes on by itself
      showText(false);
      box.hidden = true;
      if (opener) opener.focus();
    }

    close.addEventListener('click', shut);
    box.addEventListener('click', function (e) { if (e.target === box) shut(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') shut(); });
    windows[box.id] = open;
  }

  document.querySelectorAll('.gu-modal-overlay[id^="guExplainer"]').forEach(setup);
  document.addEventListener('click', function (e) {
    var link = e.target.closest && e.target.closest('[data-explainer]');
    if (!link) return;
    var name = link.getAttribute('data-explainer');
    var open = windows['guExplainer' + (name ? '-' + name : '')];
    if (!open) return;
    e.preventDefault();
    open(link);
  });
})();
