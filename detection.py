import cv2
import numpy as np

# Load the image
img = cv2.imread("robot2.jpg")
if img is None:
    raise ValueError("Image not found or path is wrong.")

scale_percent = 25  # percent of original size
width = int(img.shape[1] * scale_percent / 100)
height = int(img.shape[0] * scale_percent / 100)
img = cv2.resize(img, (width, height), interpolation=cv2.INTER_AREA)


# ArUco dictionary and parameters
aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)
parameters = cv2.aruco.DetectorParameters()

# Create detector
detector = cv2.aruco.ArucoDetector(aruco_dict, parameters)

# Detect markers
corners, ids, rejected = detector.detectMarkers(img)
# Draw detected markers
output_img = cv2.aruco.drawDetectedMarkers(img.copy(), corners, ids)

# Show result (or save if running headless)
cv2.imshow("Detected ArUco", output_img)
cv2.waitKey(0)
cv2.destroyAllWindows()
