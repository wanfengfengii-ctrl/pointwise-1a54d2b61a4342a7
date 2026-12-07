INITIAL_GAIN_STEP = 4


def scale_bed_sample(sample, gain):
    magnitude = abs(sample) * gain // INITIAL_GAIN_STEP
    return -magnitude if sample < 0 else magnitude


def mix_frame(bed, narration, narration_enabled, gain):
    spoken = narration_enabled and narration is not None
    if spoken:
        next_gain = max(1, gain - 1)
        voice = narration
    else:
        next_gain = min(INITIAL_GAIN_STEP, gain + 1)
        voice = 0
    sample = scale_bed_sample(bed, next_gain) + voice
    return max(-128, min(127, sample)), next_gain
