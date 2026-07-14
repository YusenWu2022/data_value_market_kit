# Video Evaluation Metrics

This module implements several concrete video quality metrics for the evaluation stage. Each metric converts a video dataset or video manifest into a normalized score in `[0, 1]`. The output scores become part of the evaluation vector used by later valuation and pricing modules.

## Metrics

### `video.format_probe`

Checks whether videos satisfy basic technical requirements, including whether the file can be opened, resolution, FPS, duration, codec, and optional audio stream.

For each video:

\[
Format_i=\frac{Open_i+Res_i+FPS_i+Duration_i+Codec_i+Audio_i}{K}
\]

where \(K\) is the number of enabled checks.

### `video.segmentation.pyscenedetect`

Uses PySceneDetect to estimate whether a clip is a coherent training unit or contains too many scene changes.

A simple score is:

\[
Seg_i = 1-\frac{\max(0,N_i-N^*)}{N_{\max}-N^*+\epsilon}
\]

where \(N_i\) is the detected scene count, \(N^*\) is the target scene count, and \(N_{\max}\) is the maximum reasonable scene count.

### `video.motion.optical_flow`

Uses OpenCV Farneback optical flow to measure motion strength between sampled adjacent frames. The score rewards motion close to a task-specific target level.

\[
Motion_i=\frac{1}{T-1}\sum_{t=1}^{T-1}\|\text{Flow}(I_t,I_{t+1})\|
\]

\[
MotionScore_i=\exp\left(-\frac{(Motion_i-m^*)^2}{2\sigma^2}\right)
\]

where \(m^*\) is the desired motion intensity.

### `video.temporal.ssim_consistency`

Computes adjacent-frame SSIM to estimate temporal smoothness and consistency. A static-video penalty can be applied to avoid overvaluing frozen clips.

\[
TC_i=\frac{1}{T-1}\sum_{t=1}^{T-1}SSIM(I_t,I_{t+1})
\]

If the average frame difference is below a threshold, the score is multiplied by a static penalty.

### `video.cleanliness.basic_cv`

Checks basic visual cleanliness using OpenCV, including blur, black frames, and frozen/repeated frames.

\[
Clean_i
=
0.45 Blur_i
+
0.30(1-Black_i)
+
0.25(1-Freeze_i)
\]

where `Blur` is based on Laplacian variance, `Black` is the black-frame ratio, and `Freeze` is the frozen-frame ratio.

### `video.safety.privacy_cv`

Runs lightweight privacy screening using face detection and PII text matching from OCR/caption/transcript fields.

\[
Risk_i=w_f FaceRisk_i+w_p PIIRisk_i
\]

\[
Safety_i=1-Risk_i
\]

This is a fast screening metric, not a final compliance decision.

### `video.motion_metadata`

A metadata-only fallback metric. It reads `motion_score` directly from the manifest and is mainly kept for demos without real video files.

## Shared Utilities

`io_utils.py` provides common helpers for:

- resolving video paths from manifest rows;
- reading metadata with `ffprobe` or OpenCV;
- sampling video frames;
- clipping scores to `[0, 1]`;
- falling back to manifest metadata when no video file is available.

## Optional Dependencies

Recommended installation:

```bash
pip install -e ".[video]"
```