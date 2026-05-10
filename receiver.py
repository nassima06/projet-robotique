import socket
import cv2
import numpy as np
import struct
import threading
import select
import time
from collections import defaultdict

H1 = np.array([[1.10689197e+00, -1.29157072e+00, -1.68039890e+02],
               [-9.85544548e-01, -1.82061563e+00, 6.00403880e+02],
               [8.06518340e-04, 4.09588112e-03, 1.00000000e+00]])

H2 = np.array([[-8.47883767e-01, 2.06637404e+00, 1.53219472e+01],
               [1.32906602e+00, 1.53867318e+00, -7.07677372e+02],
               [4.03375897e-04, 3.87074466e-03, 1.00000000e+00]])

class Frame:
    def __init__(self, w, h):
        self.mat = np.zeros((h, w, 3), dtype=np.uint8)
        self.id = -1

def incomingFrame(frame, iframe, frame_id):
    iframe.mat = frame.copy()
    iframe.id = frame_id

def gotFullData(data_buffer, iframe, frame_id):
    full_data = b''.join([data_buffer[i] for i in sorted(data_buffer)])
    messageLength = struct.unpack("I", full_data[0:4])[0]
    frame_data = full_data[4:]
    if len(frame_data) == messageLength:
        frame_buffer = np.frombuffer(frame_data, dtype=np.uint8)
        frame = cv2.imdecode(frame_buffer, 1)
        if frame is not None:
            incomingFrame(frame, iframe, frame_id)

def captureThread(sock, frame, stopThread, threadRunning):
    MaximumPacketSize = 1400
    timeout_ms = 0.01
    data_buffer = {}
    current_frame_id = -1
    threadRunning.set()
    while not stopThread.is_set():
        try:
            read_ready, _, _ = select.select([sock], [], [], timeout_ms)
            if read_ready:
                packet, addr = sock.recvfrom(MaximumPacketSize)
                packet_id, frame_id = struct.unpack('II', packet[:8])
                payload = packet[8:]
                if frame_id != current_frame_id:
                    if current_frame_id != -1:
                        gotFullData(data_buffer, frame, frame_id)
                    data_buffer = {}
                    current_frame_id = frame_id
                data_buffer[packet_id] = payload
        except socket.error:
            continue
    threadRunning.clear()

def detect_aruco_robots(frame):
    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)
    parameters = cv2.aruco.DetectorParameters()
    detector = cv2.aruco.ArucoDetector(aruco_dict, parameters)
    corners, ids, _ = detector.detectMarkers(frame)
    robots = []
    if ids is not None:
        for i, marker_corners in enumerate(corners):
            c = marker_corners[0]
            center = tuple(np.mean(c, axis=0).astype(int))
            
            top_mid = ((c[0][0] + c[1][0])/2, (c[0][1] + c[1][1])/2)
            direction_vector = (top_mid[0] - center[0], top_mid[1] - center[1])
            scale = 30  # pixels
            direction_point = (
                int(center[0] + direction_vector[0] * scale / np.linalg.norm([direction_vector[0], direction_vector[1]])),
                int(center[1] + direction_vector[1] * scale / np.linalg.norm([direction_vector[0], direction_vector[1]]))
            )
            
            robot_id = int(ids[i][0])
            robots.append({
                'id': robot_id,
                'position': center,
                'direction': direction_point,
                'direction_vector': direction_vector
            })
            
            cv2.circle(frame, center, 15, (0, 255, 0), 3)
            cv2.arrowedLine(frame, center, direction_point, (0, 255, 0), 2)
            cv2.putText(frame, f"Robot {robot_id}", (center[0]+20, center[1]), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,0), 1)
    return robots

ALLOWED_ROBOT_IDS = [9, 11]
robot_targets = {}  
last_target_change = defaultdict(float)
TARGET_CHANGE_COOLDOWN = 5.0  
TARGET_SWITCH_RATIO = 0.7  
TARGET_MOVEMENT_THRESHOLD = 50  

def project_point(H, point):
    """Project a point from image coordinates to field coordinates using homography"""
    x, y = point
    p = np.array([x, y, 1])
    p_proj = H @ p
    p_proj = p_proj / p_proj[2]
    return (p_proj[0], p_proj[1])

def process_frame(frame, H):
    """Process a single frame to detect balls and robots in field coordinates"""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    
    lower_red1 = np.array([0, 150, 50])      # Lower red (0-10)
    upper_red1 = np.array([10, 255, 255])
    lower_red2 = np.array([170, 150, 50])    # Upper red (170-180)
    upper_red2 = np.array([180, 255, 255])
    
    # Blue color range (narrower and more saturated)
    lower_blue = np.array([100, 100, 50])    # More saturated blue
    upper_blue = np.array([140, 255, 200])    # Less bright blue
    
    # Create masks for red and blue
    mask_red1 = cv2.inRange(hsv, lower_red1, upper_red1)
    mask_red2 = cv2.inRange(hsv, lower_red2, upper_red2)
    mask_red = cv2.bitwise_or(mask_red1, mask_red2)
    mask_blue = cv2.inRange(hsv, lower_blue, upper_blue)
    
    # Noise removal with morphological operations
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    
    mask_red = cv2.erode(mask_red, kernel, iterations=1)
    mask_red = cv2.dilate(mask_red, kernel, iterations=1)
    
    mask_blue = cv2.morphologyEx(mask_blue, cv2.MORPH_OPEN, kernel)
    
    mask_red = cv2.bitwise_and(mask_red, cv2.bitwise_not(mask_blue))
    
    def filter_contours(mask):
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filtered_mask = np.zeros_like(mask)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if 1 < area < 2000:
                # Calculate circularity for better ball detection
                perimeter = cv2.arcLength(cnt, True)
                if perimeter > 0:  
                    circularity = 4 * np.pi * area / (perimeter * perimeter)
                    if circularity > 0.80:
                        hull = cv2.convexHull(cnt)
                        hull_area = cv2.contourArea(hull)
                        if hull_area > 0:  
                            solidity = float(area) / hull_area
                            if solidity > 0.85:
                                cv2.drawContours(filtered_mask, [cnt], -1, 255, -1)
        return filtered_mask
    
    mask_red = filter_contours(mask_red)
    mask_blue = filter_contours(mask_blue)
    
    def get_positions(mask, min_area=10, max_area=500):
        positions = []
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area or area > max_area:
                continue
                
            (x, y), (w, h), angle = cv2.minAreaRect(cnt)
            aspect_ratio = float(w) / h if h != 0 else 0
            if aspect_ratio < 0.7 or aspect_ratio > 1.3:  # Not circle-like
                continue
                
            M = cv2.moments(cnt)
            if M["m00"] != 0:
                cX = int(M["m10"] / M["m00"])
                cY = int(M["m01"] / M["m00"])
                positions.append((cX, cY))
            
        return positions
    
    red_positions_img = get_positions(mask_red)
    blue_positions_img = get_positions(mask_blue)
    
    red_positions_field = [project_point(H, p) for p in red_positions_img]
    blue_positions_field = [project_point(H, p) for p in blue_positions_img]
    
    robots_img = detect_aruco_robots(frame)
    
    robots_field = []
    for r in robots_img:
        center_field = project_point(H, r['position'])
        front_field = project_point(H, r['direction'])
        direction_vector = (front_field[0] - center_field[0], 
                            front_field[1] - center_field[1])
        
        robots_field.append({
            'id': r['id'],
            'position': center_field,
            'direction_vector': direction_vector
        })
    
    return red_positions_field, blue_positions_field, robots_field

def detect_objects_in_field(frame1, frame2):
    """Detect objects in both camera views and return in field coordinates"""
    reds1, blues1, robots1 = process_frame(frame1, H1)
    reds2, blues2, robots2 = process_frame(frame2, H2)
    
    red_balls = reds1 + reds2
    blue_balls = blues1 + blues2
    all_robots = robots1 + robots2
    
    robots = [r for r in all_robots if r['id'] in ALLOWED_ROBOT_IDS]
    
    robot_infos = []
    for robot in robots:
        rotation_angle = None
        distance = None
        target_ball = None
        robot_pos = robot['position']
        robot_front = (
            robot_pos[0] + robot['direction_vector'][0],
            robot_pos[1] + robot['direction_vector'][1]
        )
        
        current_time = time.time()
        robot_id = robot['id']
        current_target = robot_targets.get(robot_id, {}).get('ball')
        last_change = last_target_change.get(robot_id, 0)
        
        nearest_ball = None
        min_distance = float('inf')
        
        for ball in red_balls:
            dx = robot_pos[0] - ball[0]
            dy = robot_pos[1] - ball[1]
            dist = np.sqrt(dx*dx + dy*dy)
            if dist < min_distance:
                min_distance = dist
                nearest_ball = ball
        
        if not nearest_ball and blue_balls:
            for ball in blue_balls:
                dx = robot_pos[0] - ball[0]
                dy = robot_pos[1] - ball[1]
                dist = np.sqrt(dx*dx + dy*dy)
                if dist < min_distance:
                    min_distance = dist
                    nearest_ball = ball
        
        should_switch = False
        if nearest_ball:
            if current_target is None:
                should_switch = True
            else:
                current_target_moved = False
                if 'last_pos' in robot_targets[robot_id]:
                    last_pos = robot_targets[robot_id]['last_pos']
                    movement = np.sqrt((current_target[0] - last_pos[0])**2 + 
                                     (current_target[1] - last_pos[1])**2)
                    if movement > TARGET_MOVEMENT_THRESHOLD:
                        current_target_moved = True
                
                current_dist = np.sqrt((robot_pos[0] - current_target[0])**2 + 
                                     (robot_pos[1] - current_target[1])**2)
                
                new_dist = min_distance
                
                time_since_change = current_time - last_change
                
                if (current_target_moved or 
                    (time_since_change >= TARGET_CHANGE_COOLDOWN and new_dist < current_dist) or
                    (new_dist < current_dist * TARGET_SWITCH_RATIO)):
                    should_switch = True
            
            if should_switch:
                target_ball = nearest_ball
                robot_targets[robot_id] = {
                    'ball': target_ball, 
                    'distance': min_distance,
                    'last_pos': target_ball, 
                    'ball_id': id(target_ball)  
                }
                last_target_change[robot_id] = current_time
            else:
                target_ball = current_target

                dx = robot_pos[0] - target_ball[0]
                dy = robot_pos[1] - target_ball[1]
                min_distance = np.sqrt(dx*dx + dy*dy)
                

                if robot_id in robot_targets:

                    current_ball = None
                    min_dist = float('inf')
                    
                    for ball in red_balls + blue_balls:
                        dist = np.sqrt((ball[0] - target_ball[0])**2 + 
                                     (ball[1] - target_ball[1])**2)
                        if dist < TARGET_MOVEMENT_THRESHOLD and dist < min_dist:
                            current_ball = ball
                            min_dist = dist
                    
                    if current_ball is not None:
                        robot_targets[robot_id]['ball'] = current_ball
                        robot_targets[robot_id]['last_pos'] = current_ball
                        target_ball = current_ball  
                        robot_targets[robot_id]['frames_not_seen'] = 0  
                    else:
                        if 'frames_not_seen' not in robot_targets[robot_id]:
                            robot_targets[robot_id]['frames_not_seen'] = 0
                        robot_targets[robot_id]['frames_not_seen'] += 1
                        
                        if robot_targets[robot_id]['frames_not_seen'] > 10: 
                            target_ball = None
                            robot_targets[robot_id]['ball'] = None
                    
                    if target_ball is not None:
                        dx = robot_pos[0] - target_ball[0]
                        dy = robot_pos[1] - target_ball[1]
                        min_distance = np.sqrt(dx*dx + dy*dy)
                        robot_targets[robot_id]['distance'] = min_distance
            

            if target_ball is not None:
                rotation_angle, distance = calculate_rotation_angle(
                    robot_pos, robot_front, target_ball
                )
            else:
                rotation_angle = None
                distance = None
        
        robot_infos.append({
            'id': robot['id'],
            'position': robot_pos,
            'direction': robot_front,
            'rotation_angle': rotation_angle,
            'distance': distance,
            'target_ball': target_ball
        })
    
    return red_balls, blue_balls, robot_infos

def calculate_rotation_angle(robot_pos, robot_direction, ball_pos):
    """
    Calculate the optimal rotation angle to turn towards the ball.
    
    Args:
        robot_pos: (x, y) position of the robot
        robot_direction: (x, y) endpoint of the robot's direction vector
        ball_pos: (x, y) position of the target ball
        
    Returns:
        rotation_angle: Angle in degrees to rotate (positive for right, negative for left)
        distance: Distance to the ball in pixels
    """

    robot_vector = (robot_direction[0] - robot_pos[0], robot_direction[1] - robot_pos[1])
    robot_vector_norm = np.sqrt(robot_vector[0]**2 + robot_vector[1]**2)
    

    if robot_vector_norm < 1e-6:
        return 0, 0
        
    robot_unit_vector = (robot_vector[0] / robot_vector_norm, robot_vector[1] / robot_vector_norm)
    

    ball_vector = (ball_pos[0] - robot_pos[0], ball_pos[1] - robot_pos[1])
    ball_vector_norm = np.sqrt(ball_vector[0]**2 + ball_vector[1]**2)
    
    if ball_vector_norm < 1e-6:
        return 0, 0
        
    ball_unit_vector = (ball_vector[0] / ball_vector_norm, ball_vector[1] / ball_vector_norm)
    
    robot_angle = np.arctan2(robot_unit_vector[1], robot_unit_vector[0])
    ball_angle = np.arctan2(ball_vector[1], ball_vector[0])
    
    angle_diff = (ball_angle - robot_angle + np.pi) % (2 * np.pi) - np.pi
    angle_deg = np.degrees(angle_diff)

    angle_deg = -angle_deg
    
    return angle_deg, ball_vector_norm

def get_robot_command(rotation_angle, distance, ball_detected):
    """
    Determine the robot command based on rotation angle and distance.
    
    Args:
        rotation_angle: Angle in degrees to rotate (positive for right, negative for left)
        distance: Distance to the ball in pixels
        ball_detected: Whether a ball has been detected
        
    Returns:
        command: String command for the robot
    """
    current_time = time.time()
    
    if not hasattr(get_robot_command, 'last_command_time'):
        get_robot_command.last_command_time = 0
        get_robot_command.last_command = None
        get_robot_command.min_rotation_time = 0.3
        get_robot_command.grab_attempts = 0
        get_robot_command.last_grab_time = 0
        get_robot_command.release_count = 0
        get_robot_command.release_start_time = 0
        get_robot_command.in_release_sequence = False
    
    if get_robot_command.in_release_sequence:
        time_since_release_start = current_time - get_robot_command.release_start_time
        if time_since_release_start < 0.2 * 5 + 0.1:  
            if time_since_release_start - (get_robot_command.release_count * 0.2) >= 0.2:
                get_robot_command.release_count += 1
                return "RELEASE"
            return get_robot_command.last_command
        else:
            get_robot_command.in_release_sequence = False
            get_robot_command.release_count = 0
            return "SEARCH"  
    
    if not ball_detected:
        if (get_robot_command.last_command == "GRAB" and 
            current_time - get_robot_command.last_grab_time < 1.0):
            get_robot_command.in_release_sequence = True
            get_robot_command.release_start_time = current_time
            get_robot_command.release_count = 1
            return "RELEASE"
        return "SEARCH"
    

    angle_threshold = 15  
    distance_threshold = 50  
    angle_tolerance = 15  
    

    if abs(rotation_angle) < angle_tolerance:
        effective_angle = 0 
    else:
        effective_angle = rotation_angle
    
    time_since_last_command = current_time - get_robot_command.last_command_time
    
    if time_since_last_command < get_robot_command.min_rotation_time and get_robot_command.last_command in ["LEFT", "RIGHT"]:
        return get_robot_command.last_command
    
    if abs(effective_angle) > angle_threshold:
        if effective_angle > 0:
            command = "RIGHT" 
            print(f"Angle too large: {effective_angle:.1f}° > {angle_threshold}°, turning RIGHT")
        else:
            command = "LEFT"
            print(f"Angle too large: {effective_angle:.1f}° > {angle_threshold}°, turning LEFT")
    elif distance > distance_threshold:
        command = "FORWARD"
        print(f"Moving FORWARD to target, distance: {distance:.1f} > {distance_threshold}")
    else:
        command = "GRAB"
        get_robot_command.last_grab_time = current_time
        print(f"GRABBING! Distance: {distance:.1f}, Angle: {effective_angle:.1f}°")

    if command != get_robot_command.last_command:
        get_robot_command.last_command_time = current_time
        get_robot_command.last_command = command
    
    return command

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    sock.bind(("", 8080))
    
    command_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    SERVER_IP = "127.0.0.1" 
    SERVER_PORT = 8081      
    
    frame = Frame(640, 480)  
    stopProgram = threading.Event()
    stopThread = threading.Event()
    threadRunning = threading.Event()
    
    thread = threading.Thread(
        target=captureThread,
        args=[sock, frame, stopThread, threadRunning],
        daemon=True
    )
    thread.start()
    
    try:
        
        while not stopProgram.is_set():
            if frame.mat.any():
                display_frame = frame.mat.copy()
                
                height = display_frame.shape[0]
                frame1 = display_frame[:height//2, :]
                frame2 = display_frame[height//2:, :]
                
                red_pos, blue_pos, robot_infos = detect_objects_in_field(frame1, frame2)
                
                def project_field_to_image(H, point, frame, is_top_camera=True):
                    x, y = point
                    p = np.array([x, y, 1])
                    p_proj = np.linalg.inv(H) @ p
                    p_proj = p_proj / p_proj[2]
                    if not is_top_camera:
                        p_proj[1] += frame.shape[0]
                    return (int(p_proj[0]), int(p_proj[1]))

                for pos, color, label in [(red_pos, (0, 0, 255), 'Red Ball'),
                                        (blue_pos, (255, 0, 0), 'Blue Ball')]:
                    for point in pos:
                        img_point = project_field_to_image(H1, point, frame1, True)
                        cv2.circle(display_frame, img_point, 10, color, 2)
                        cv2.putText(display_frame, f"{label} (Top)", (img_point[0] + 10, img_point[1]),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
                    
                    for point in pos:
                        img_point = project_field_to_image(H2, point, frame2, False)
                        cv2.circle(display_frame, img_point, 10, color, 2)
                        cv2.putText(display_frame, f"{label} (Bottom)", (img_point[0] + 10, img_point[1]),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
                
                for robot in robot_infos:
                    info_text = []
                    if robot['rotation_angle'] is not None:
                        info_text.append(f"Rotation: {robot['rotation_angle']:.1f} deg")
                    if robot['distance'] is not None:
                        info_text.append(f"Distance: {robot['distance']:.1f} px")
                    
                    if robot['position'][1] < 0:  # Top camera view
                        img_pos = project_field_to_image(H1, robot['position'], frame1, True)
                        img_dir = project_field_to_image(H1, robot['direction'], frame1, True)
                        cv2.circle(display_frame, img_pos, 15, (0, 255, 0), 3)
                        cv2.arrowedLine(display_frame, img_pos, img_dir, (0, 255, 0), 2)
                        cv2.putText(display_frame, f"Robot {robot['id']} (Top)", (img_pos[0]+20, img_pos[1]),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,0), 1)
                    else:  #Bottom
                        img_pos = project_field_to_image(H2, robot['position'], frame2, False)
                        img_dir = project_field_to_image(H2, robot['direction'], frame2, False)
                        cv2.circle(display_frame, img_pos, 15, (0, 255, 0), 3)
                        cv2.arrowedLine(display_frame, img_pos, img_dir, (0, 255, 0), 2)
                        cv2.putText(display_frame, f"Robot {robot['id']}", (img_pos[0]+20, img_pos[1]),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,0), 1)
                    
                    if robot['target_ball'] is not None:
                        
                        robot_in_top = robot['position'][1] < frame1.shape[0]//2
                        target_in_top = robot['target_ball'][1] < frame1.shape[0]//2
                        
                        if robot_in_top == target_in_top:  
                            if robot_in_top:  
                                robot_img_pos = project_field_to_image(H1, robot['position'], frame1, True)
                                target_pos = project_field_to_image(H1, robot['target_ball'], frame1, True)
                            else:  
                                robot_img_pos = project_field_to_image(H2, robot['position'], frame2, False)
                                target_pos = project_field_to_image(H2, robot['target_ball'], frame2, False)
                            
                            cv2.arrowedLine(display_frame, robot_img_pos, target_pos, (255, 0, 255), 2)
                            cv2.circle(display_frame, target_pos, 8, (255, 0, 255), -1)
                            cv2.putText(display_frame, "Target Ball", (target_pos[0]+10, target_pos[1]),
                                      cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 255), 1)
                    
                    for i, text in enumerate(info_text):
                        cv2.putText(display_frame, text, (10, 30 + i * 30 + 30 * robot['id']),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                    
                    if robot['rotation_angle'] is not None and robot['distance'] is not None:
                        new_command = get_robot_command(robot['rotation_angle'], robot['distance'], robot['target_ball'] is not None)
                        new_command = get_robot_command(robot['rotation_angle'], robot['distance'], robot['target_ball'] is not None)
                        command_str = f"{robot['id']}:{new_command}"
                        try:
                            print(f"Sending command: {command_str}")
                            command_sock.sendto(command_str.encode(), (SERVER_IP, SERVER_PORT))
                            if new_command == "LEFT" or new_command == "RIGHT" or new_command == "SEARCH":
                                time.sleep(0.2) # Adjust delay as needed
                        except Exception as e:
                            print(f"Error sending command: {e}")
                
                cv2.imshow("Robot Detection", display_frame)
            
            # Exit on 'q'
            if cv2.waitKey(1) & 0xFF == ord('q'):
                stopProgram.set()
                
    except KeyboardInterrupt:
        stopProgram.set()
    
    # Cleanup
    stopThread.set()
    while threadRunning.is_set():
        time.sleep(0.1)
    sock.close()
    command_sock.close()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()