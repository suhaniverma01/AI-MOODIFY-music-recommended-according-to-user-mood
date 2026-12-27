"""Procedural Full-Length Music Synthesis Engine for MOODIFY.

Generates authentic, license-free, multi-section full-length instrumental tracks
(150 to 210 seconds / 2.5 to 3.5 minutes) with evolving musical arrangement:
Intro -> Verse 1 -> Chorus -> Verse 2 -> Bridge -> Outro.

Synthesizes 4 distinct polyphonic audio layers:
1. Bassline: Deep tuned sub-bass / 808 with envelope decay.
2. Harmonic Pads: Warm triad/7th chord progressions with chorus shimmer.
3. Melodic Leads: Evolving scale-based melodic motifs and arpeggios.
4. Percussive Rhythm: Synthesized kick, snare/clap, and closed/open hi-hats.
"""
import io
import math
import wave
import numpy as np


# Standard MIDI to frequency converter
def midi_to_freq(midi_note: float) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


# Musical scales (semitone intervals from root)
SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 17, 19],
    "minor": [0, 2, 3, 5, 7, 8, 10, 12, 14, 15, 17, 19],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11, 12, 14, 15, 18, 19],
    "pentatonic": [0, 2, 4, 7, 9, 12, 14, 16, 19, 21],
    "bollywood_khamaj": [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 17],
    "bollywood_bhairav": [0, 1, 4, 5, 7, 8, 11, 12, 13, 16, 17],
    "kpop_dance": [0, 3, 5, 7, 10, 12, 15, 17, 19],
}

# Diatonic Chord Progressions (root offset per bar in scale degree)
PROGRESSIONS = {
    "pop": [0, 7, 9, 5],            # I - V - vi - IV
    "emotional": [9, 5, 0, 7],      # vi - IV - I - V
    "dark_dance": [0, 3, 7, 5],     # i - III - v - iv
    "bollywood": [0, 5, 7, 0],      # i - iv - v - i
    "chill": [0, 4, 5, 2],          # I - iii - IV - ii
}


def synthesize_full_length_track(
    root_midi: int = 60,
    scale_name: str = "major",
    bpm: int = 110,
    seed: int = 42,
    seconds: int = 160,
    style: str = "pop",
    rate: int = 22050,
) -> tuple[bytes, int]:
    """Synthesize a complete full-length audio track (150-210 seconds).
    
    Returns:
        (wav_bytes, actual_duration_seconds)
    """
    total_samples = int(rate * seconds)
    t = np.linspace(0, seconds, total_samples, endpoint=False)
    
    scale_intervals = SCALES.get(scale_name, SCALES["major"])
    beat_sec = 60.0 / bpm
    bar_sec = beat_sec * 4.0
    total_bars = int(seconds / bar_sec) + 1
    
    # Pick progression
    prog = PROGRESSIONS.get(style, PROGRESSIONS["pop"])
    
    # Arrangement sections across the timeline (percentages)
    # Intro: 0-10%, Verse 1: 10-30%, Chorus 1: 30-55%, Verse 2: 55-75%, Bridge: 75-88%, Outro: 88-100%
    intro_end = int(total_samples * 0.10)
    v1_end = int(total_samples * 0.30)
    c1_end = int(total_samples * 0.55)
    v2_end = int(total_samples * 0.75)
    bridge_end = int(total_samples * 0.88)
    
    # Section presence flags
    has_drums = np.zeros(total_samples, dtype=np.float32)
    has_drums[v1_end:bridge_end] = 1.0
    has_drums[intro_end:v1_end] = 0.5
    has_drums[bridge_end:] = 0.3
    
    has_bass = np.zeros(total_samples, dtype=np.float32)
    has_bass[intro_end:] = 1.0
    
    intensity = np.ones(total_samples, dtype=np.float32) * 0.7
    intensity[:intro_end] = 0.5
    intensity[v1_end:c1_end] = 1.0  # Chorus peak
    intensity[v2_end:bridge_end] = 0.9
    intensity[bridge_end:] = 0.4    # Outro fade
    
    # -------------------------------------------------------------
    # 1. Harmonic Chords & Pads Layer
    # -------------------------------------------------------------
    pad_audio = np.zeros(total_samples, dtype=np.float32)
    for bar in range(total_bars):
        bar_start_sample = int(bar * bar_sec * rate)
        bar_end_sample = min(total_samples, int((bar + 1) * bar_sec * rate))
        if bar_start_sample >= total_samples:
            break
            
        chord_root_step = prog[bar % len(prog)]
        root_freq = midi_to_freq(root_midi + chord_root_step)
        third_freq = midi_to_freq(root_midi + chord_root_step + 4)
        fifth_freq = midi_to_freq(root_midi + chord_root_step + 7)
        
        chunk_len = bar_end_sample - bar_start_sample
        chunk_t = t[bar_start_sample:bar_end_sample]
        
        # Envelope with soft attack and release
        env = np.sin(np.pi * np.linspace(0, 1, chunk_len)) ** 0.5
        
        chord_chunk = (
            0.35 * np.sin(2 * np.pi * root_freq * chunk_t) +
            0.25 * np.sin(2 * np.pi * third_freq * chunk_t) +
            0.20 * np.sin(2 * np.pi * fifth_freq * chunk_t) +
            0.15 * np.sin(2 * np.pi * (root_freq * 2.01) * chunk_t)  # Chorus detune
        ) * env
        
        pad_audio[bar_start_sample:bar_end_sample] += chord_chunk

    # -------------------------------------------------------------
    # 2. Bassline Layer
    # -------------------------------------------------------------
    bass_audio = np.zeros(total_samples, dtype=np.float32)
    total_beats = int(seconds / beat_sec) + 1
    for beat in range(total_beats):
        b_start = int(beat * beat_sec * rate)
        b_end = min(total_samples, int((beat + 1) * beat_sec * rate))
        if b_start >= total_samples:
            break
            
        bar_num = int(beat / 4)
        chord_root_step = prog[bar_num % len(prog)]
        bass_note = root_midi - 24 + chord_root_step
        bass_freq = midi_to_freq(bass_note)
        
        chunk_len = b_end - b_start
        chunk_t = t[b_start:b_end] - (b_start / rate)
        
        # Punchy decay envelope for bass note
        bass_env = np.exp(-3.5 * chunk_t / beat_sec)
        bass_chunk = (
            0.50 * np.sin(2 * np.pi * bass_freq * chunk_t) +
            0.25 * np.sin(4 * np.pi * bass_freq * chunk_t) +
            0.10 * np.sin(6 * np.pi * bass_freq * chunk_t)
        ) * bass_env
        
        bass_audio[b_start:b_end] += bass_chunk
    
    bass_audio = bass_audio * has_bass

    # -------------------------------------------------------------
    # 3. Melodic Arpeggio / Lead Layer
    # -------------------------------------------------------------
    lead_audio = np.zeros(total_samples, dtype=np.float32)
    subdiv_sec = beat_sec / 2.0  # Eighth-note arpeggios
    total_steps = int(seconds / subdiv_sec) + 1
    
    np.random.seed(seed)
    melody_pattern = [0, 2, 4, 2, 5, 4, 2, 1]
    
    for step in range(total_steps):
        s_start = int(step * subdiv_sec * rate)
        s_end = min(total_samples, int((step + 1) * subdiv_sec * rate))
        if s_start >= total_samples:
            break
            
        note_idx = melody_pattern[step % len(melody_pattern)]
        scale_offset = scale_intervals[note_idx % len(scale_intervals)]
        lead_note = root_midi + 12 + scale_offset
        lead_freq = midi_to_freq(lead_note)
        
        chunk_len = s_end - s_start
        chunk_t = t[s_start:s_end] - (s_start / rate)
        
        lead_env = np.exp(-4.0 * chunk_t / subdiv_sec)
        lead_chunk = (
            0.30 * np.sin(2 * np.pi * lead_freq * chunk_t) +
            0.15 * np.sin(4 * np.pi * lead_freq * chunk_t)
        ) * lead_env
        
        lead_audio[s_start:s_end] += lead_chunk

    # -------------------------------------------------------------
    # 4. Drum Rhythm Layer (Kick on 1 & 3, Snare on 2 & 4, Hi-hat on 8ths)
    # -------------------------------------------------------------
    drum_audio = np.zeros(total_samples, dtype=np.float32)
    for beat in range(total_beats):
        b_start = int(beat * beat_sec * rate)
        b_end = min(total_samples, int((beat + 1) * beat_sec * rate))
        if b_start >= total_samples:
            break
            
        chunk_len = b_end - b_start
        chunk_t = t[b_start:b_end] - (b_start / rate)
        
        beat_in_bar = beat % 4
        # Kick on beat 0 and beat 2
        if beat_in_bar in (0, 2):
            kick_freq = 130.0 * np.exp(-30.0 * chunk_t) + 45.0
            kick_phase = 2 * np.pi * np.cumsum(kick_freq) / rate
            kick_env = np.exp(-12.0 * chunk_t)
            drum_audio[b_start:b_end] += 0.45 * np.sin(kick_phase) * kick_env
            
        # Snare / Clap on beat 1 and beat 3
        if beat_in_bar in (1, 3):
            noise = np.random.uniform(-1.0, 1.0, chunk_len)
            snare_tone = np.sin(2 * np.pi * 180.0 * chunk_t)
            snare_env = np.exp(-15.0 * chunk_t)
            drum_audio[b_start:b_end] += (0.25 * noise + 0.15 * snare_tone) * snare_env
            
        # Hi-hat on every 8th note
        hh_sub = int(chunk_len / 2)
        if hh_sub > 0:
            hh_noise1 = np.random.uniform(-1.0, 1.0, hh_sub) * np.exp(-40.0 * chunk_t[:hh_sub])
            drum_audio[b_start:b_start + hh_sub] += 0.08 * hh_noise1
            if hh_sub * 2 <= chunk_len:
                hh_noise2 = np.random.uniform(-1.0, 1.0, hh_sub) * np.exp(-40.0 * chunk_t[:hh_sub])
                drum_audio[b_start + hh_sub:b_start + 2 * hh_sub] += 0.08 * hh_noise2

    drum_audio = drum_audio * has_drums

    # -------------------------------------------------------------
    # Mixdown & Master Limiting
    # -------------------------------------------------------------
    mix = (
        0.32 * pad_audio +
        0.35 * bass_audio +
        0.28 * lead_audio +
        0.30 * drum_audio
    ) * intensity
    
    # Master Fade-In (1.5s) and Fade-Out (3.5s)
    fade_in_samples = int(1.5 * rate)
    fade_out_samples = int(3.5 * rate)
    
    if fade_in_samples < total_samples:
        mix[:fade_in_samples] *= np.linspace(0, 1, fade_in_samples)
    if fade_out_samples < total_samples:
        mix[-fade_out_samples:] *= np.linspace(1, 0, fade_out_samples)
        
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.90  # Normalize to -0.9 dB peak
        
    audio_int16 = (mix * 32767.0).astype(np.int16)
    
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)      # Mono for lightweight streaming & fast load
        w.setsampwidth(2)      # 16-bit PCM
        w.setframerate(rate)   # 22.05 kHz CD-tier sampling
        w.writeframes(audio_int16.tobytes())
        
    return out.getvalue(), seconds

