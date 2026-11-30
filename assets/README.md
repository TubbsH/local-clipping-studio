`face_landmarker.task` is Google's MediaPipe FaceLandmarker float16 model, version 1.

Official model documentation: https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker

Model download: https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task

The model runs locally on selected clips. Face landmarks and mouth movement are used to estimate the visible active speaker; no identity recognition or voice identification is performed.

`face_detection_yunet.onnx` is OpenCV Zoo's YuNet model, `face_detection_yunet_2026may.onnx`, downloaded from https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet. Its MIT license is in `YUNET-LICENSE.txt`. It locates small faces in wide shots before the facial-landmark pass; a mouth-region motion estimate is used when the mouth landmarks are obscured.
