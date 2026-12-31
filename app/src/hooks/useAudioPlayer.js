import { useCallback, useEffect, useRef, useState } from "react";

export function useAudioPlayer(src, startAt = 0) {
  const audioRef = useRef(null);
  const audioContextRef = useRef(null);
  const analyserRef = useRef(null);
  const volumeRef = useRef(0.76);
  const currentTimeRef = useRef(startAt);
  const pendingSwitchRef = useRef(null);
  const rangeEndRef = useRef(null);
  const rangeTimerRef = useRef(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [isRangePlaying, setIsRangePlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(startAt);
  const [duration, setDuration] = useState(0);
  const [volume, setVolumeState] = useState(0.76);

  const clearRangeStop = useCallback(() => {
    rangeEndRef.current = null;
    setIsRangePlaying(false);
    if (rangeTimerRef.current) {
      clearInterval(rangeTimerRef.current);
      rangeTimerRef.current = null;
    }
  }, []);

  const ensureAnalyser = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio) return null;

    if (!audioContextRef.current) {
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (!AudioContext) return null;
      const context = new AudioContext();
      const source = context.createMediaElementSource(audio);
      const analyser = context.createAnalyser();
      analyser.fftSize = 2048;
      analyser.smoothingTimeConstant = 0.82;
      source.connect(analyser);
      analyser.connect(context.destination);
      audioContextRef.current = context;
      analyserRef.current = analyser;
    }

    if (audioContextRef.current.state === "suspended") {
      await audioContextRef.current.resume();
    }
    return analyserRef.current;
  }, []);

  useEffect(() => {
    const pending = pendingSwitchRef.current;
    pendingSwitchRef.current = null;
    clearRangeStop();

    if (pending) {
      currentTimeRef.current = pending.time;
      setCurrentTime(pending.time);
      setIsPlaying(pending.play);
    } else {
      currentTimeRef.current = startAt;
      setIsPlaying(false);
      setCurrentTime(startAt);
      setDuration(0);
    }
    if (!src) return undefined;

    const audio = new Audio();
    // The service is another origin: without CORS the analyser would only hear silence.
    audio.crossOrigin = "anonymous";
    audio.preload = "metadata";
    audio.src = src;
    audio.volume = volumeRef.current;
    audioRef.current = audio;

    let appliedPending = false;
    let cancelled = false;

    const syncTime = () => {
      const tNow = audio.currentTime || 0;
      currentTimeRef.current = tNow;
      setCurrentTime(tNow);
      if (rangeEndRef.current != null && tNow >= rangeEndRef.current) {
        const stopAt = rangeEndRef.current;
        audio.pause();
        audio.currentTime = stopAt;
        currentTimeRef.current = stopAt;
        setCurrentTime(stopAt);
        setIsPlaying(false);
        clearRangeStop();
      }
    };

    const syncDuration = () => {
      const nextDuration = Number.isFinite(audio.duration) ? audio.duration : 0;
      setDuration(nextDuration);
      if (pending && !appliedPending && nextDuration > 0) {
        appliedPending = true;
        const target = Math.max(0, Math.min(pending.time, nextDuration));
        audio.currentTime = target;
        currentTimeRef.current = target;
        setCurrentTime(target);
        if (pending.play) {
          ensureAnalyser()
            .then(() => {
              if (!cancelled && audioRef.current === audio) return audio.play();
              return undefined;
            })
            .then(() => {
              if (!cancelled && audioRef.current === audio) setIsPlaying(true);
            })
            .catch(() => {
              if (!cancelled && audioRef.current === audio) setIsPlaying(false);
            });
        }
      } else if (!pending && audio.currentTime === 0 && startAt > 0 && nextDuration > startAt) {
        audio.currentTime = startAt;
        currentTimeRef.current = startAt;
        setCurrentTime(startAt);
      }
    };

    const syncEnded = () => {
      setIsPlaying(false);
      clearRangeStop();
    };

    audio.addEventListener("timeupdate", syncTime);
    audio.addEventListener("loadedmetadata", syncDuration);
    audio.addEventListener("durationchange", syncDuration);
    audio.addEventListener("ended", syncEnded);

    return () => {
      cancelled = true;
      clearRangeStop();
      audio.pause();
      audio.removeEventListener("timeupdate", syncTime);
      audio.removeEventListener("loadedmetadata", syncDuration);
      audio.removeEventListener("durationchange", syncDuration);
      audio.removeEventListener("ended", syncEnded);
      audioContextRef.current?.close();
      audioContextRef.current = null;
      analyserRef.current = null;
      audioRef.current = null;
    };
  }, [src, startAt, clearRangeStop, ensureAnalyser]);

  const preservePosition = useCallback(() => {
    const audio = audioRef.current;
    pendingSwitchRef.current = {
      time: audio ? audio.currentTime || 0 : currentTimeRef.current,
      play: Boolean(audio && !audio.paused),
    };
  }, []);

  const pause = useCallback(() => {
    clearRangeStop();
    const audio = audioRef.current;
    if (audio && !audio.paused) {
      audio.pause();
    }
    setIsPlaying(false);
  }, [clearRangeStop]);

  const toggle = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio) return;
    clearRangeStop();
    if (audio.paused) {
      await ensureAnalyser();
      await audio.play();
      setIsPlaying(true);
    } else {
      audio.pause();
      setIsPlaying(false);
    }
  }, [clearRangeStop, ensureAnalyser]);

  const playRange = useCallback(async (start, end) => {
    const audio = audioRef.current;
    if (!audio) return;
    clearRangeStop();
    const maxDur = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : end;
    const lo = Math.max(0, Math.min(start, maxDur));
    const hi = Math.max(lo, Math.min(end, maxDur));
    audio.currentTime = lo;
    currentTimeRef.current = lo;
    setCurrentTime(lo);
    rangeEndRef.current = hi;
    setIsRangePlaying(true);
    await ensureAnalyser();
    await audio.play();
    setIsPlaying(true);
    // Poll at 60 ms so audition stops accurately at the selection boundary.
    rangeTimerRef.current = setInterval(() => {
      const a = audioRef.current;
      if (!a || a.paused || rangeEndRef.current == null) {
        clearRangeStop();
        return;
      }
      if (a.currentTime >= rangeEndRef.current) {
        const stopAt = rangeEndRef.current;
        a.pause();
        a.currentTime = stopAt;
        currentTimeRef.current = stopAt;
        setCurrentTime(stopAt);
        setIsPlaying(false);
        clearRangeStop();
      } else {
        currentTimeRef.current = a.currentTime;
        setCurrentTime(a.currentTime);
      }
    }, 60);
  }, [clearRangeStop, ensureAnalyser]);

  const seek = useCallback((time) => {
    clearRangeStop();
    const audio = audioRef.current;
    if (!audio) return;
    const next = Math.max(0, Math.min(time, audio.duration || 0));
    audio.currentTime = next;
    currentTimeRef.current = next;
    setCurrentTime(next);
  }, [clearRangeStop]);

  const skip = useCallback((seconds) => {
    const audio = audioRef.current;
    seek((audio?.currentTime || 0) + seconds);
  }, [seek]);

  const setVolume = useCallback((nextVolume) => {
    const value = Math.max(0, Math.min(1, nextVolume));
    volumeRef.current = value;
    if (audioRef.current) audioRef.current.volume = value;
    setVolumeState(value);
  }, []);

  return {
    analyserRef,
    currentTime,
    duration,
    isPlaying,
    isRangePlaying,
    pause,
    playRange,
    preservePosition,
    seek,
    setVolume,
    skip,
    toggle,
    volume,
  };
}
