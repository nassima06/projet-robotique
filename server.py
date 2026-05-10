#!/usr/bin/env python3
import socket
import time
import threading
import select

# Server configuration for receiving commands from receiver.py
SERVER_IP = "0.0.0.0"  # Listen on all interfaces
SERVER_PORT = 8081      # Port for receiving commands from receiver.py

# Create UDP sockets
robot_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # For sending to robot
server_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # For receiving from receiver.py
server_sock.bind((SERVER_IP, SERVER_PORT))
server_sock.setblocking(False)

# Define valid commands and their corresponding robot actions
valid_commands = {
    "FORWARD": "FORWARD",  # Move forward
    "LEFT": "LEFT",        # Rotate left
    "RIGHT": "RIGHT",      # Rotate right
    "BACKWARD": "BACKWARD",  # Move backward
    "STOP": "STOP",        # Stop moving
    "SEARCH": "LEFT",      # When searching for balls, slowly rotate
    "GRAB": "GRAB"         # Grab the ball with the gripper
}

# Add mapping for multiple robots
ROBOT_ADDRESSES = {
    9: ("192.168.58.178", 8888),  # Robot with ArUco ID 9
    11: ("192.168.58.133", 8888),  # Robot with ArUco ID 11
}

# Command handling configuration
cooldown = 0.1  # Minimum time between commands
command_timeout = 0.5  # Time after which to send STOP if no new command

# Track robot states
class RobotState:
    def __init__(self):
        self.last_command = None
        self.last_command_time = 0
        self.sequence_step = 0
        self.sequence_start_time = 0
        self.last_stop_time = 0
        self.grab_attempts = 0
        self.last_grab_time = 0
        self.is_in_cooldown = False
        self.cooldown_start_time = 0

robot_states = {robot_id: RobotState() for robot_id in ROBOT_ADDRESSES}

# Robot state variables
# NOTE: This RobotState is a single global state, not per-robot.
# For multi-robot control, each robot would ideally have its own state.
class RobotState:
    def __init__(self):
        self.current_command = "STOP"
        self.has_ball = False
        self.in_ball_capture_sequence = False
        self.sequence_start_time = 0
        self.sequence_step = 0

# Initialize robot state
robot_state = RobotState()

def ball_capture_sequence():
    """
    Implements the capture sequence once we've grabbed a ball:
    1. Grab the ball
    2. Rotate 180 degrees
    3. Move forward for 2 seconds
    4. Return to normal operation
    """
    current_time = time.time()
    elapsed_time = current_time - robot_state.sequence_start_time
    
    if robot_state.sequence_step == 0:  # Grabbing the ball
        print("Sequence: Grabbing the ball")
        robot_state.has_ball = True
        robot_state.sequence_step = 1
        robot_state.sequence_start_time = current_time
        return "GRAB"
        
    elif robot_state.sequence_step == 1:  # Rotating 180 degrees
        if elapsed_time < 2.0:  # Approximate time to rotate 180 degrees
            print("Sequence: Rotating 180 degrees")
            return "LEFT"  
        else:
            robot_state.sequence_step = 2
            robot_state.sequence_start_time = current_time
            return "LEFT"
            
    elif robot_state.sequence_step == 2:  # Moving forward for 2 seconds
        if elapsed_time < 2.0:
            print("Sequence: Moving forward")
            return "FORWARD"
        else:
            # End the sequence
            robot_state.in_ball_capture_sequence = False
            robot_state.sequence_step = 0
            # After the sequence, let go of the ball
            robot_state.has_ball = False
            print("Sequence: Complete - returning to normal operation")
            return "STOP"
    
    return "STOP"  # Default fallback

def process_command(command):
    parts = command.split(':')
    if len(parts) >= 2:
        try:
            robot_id = int(parts[0])
            cmd = parts[1].strip()
            angle = None
            if cmd == "ROTATE" and len(parts) == 3:
                try:
                    angle = float(parts[2])
                    return robot_id, f"ROTATE:{angle:.1f}", command
                except ValueError:
                    print(f"Malformed ROTATE command angle: {command}")
                    return None, None, None
            # If we're in a capture sequence, follow that instead of external commands
            # (per-robot state could be implemented if needed)
            if cmd == "GRAB":
                print(f"Robot {robot_id} starting ball capture sequence")
            # Otherwise, send the command as-is to the robot
            if cmd in valid_commands:
                return robot_id, valid_commands[cmd], command
            else:
                print(f"Unknown command format or invalid command: {command}")
                return None, None, None
        except ValueError:
            print(f"Malformed command ID: {command}")
            return None, None, None
    else:
        print(f"Command missing robot ID or command: {command}")
        return None, None, None

def send_release_commands(count=5, delay=0.1):
    """Send multiple RELEASE commands to all robots"""
    for i in range(count):
        for robot_id, (robot_ip, robot_port) in ROBOT_ADDRESSES.items():
            if robot_id == 9 :
                robot_sock.sendto("GRAB".encode(), (robot_ip, robot_port))
            else :
                robot_sock.sendto("RELEASE".encode(), (robot_ip, robot_port))
                print(f"Sent RELEASE to robot {robot_id} at {robot_ip}:{robot_port} ({i+1}/{count})")
    if robot_id == 9 :
        robot_sock.sendto("PREPARE".encode(), (robot_ip, robot_port))
        
        time.sleep(delay)  # For sending to robot

last_command_time = 0  # Add this before the loop

try:
    print(f"Server started. Listening for commands on port {SERVER_PORT}...")
    # Send RELEASE commands to all robots at startup
    print("Sending RELEASE commands to all robots...")
    send_release_commands(count=5, delay=0.2)
    print("Initial RELEASE commands sent")
    
    while True:
        try:
            current_time = time.time()  
            readable, _, _ = select.select([server_sock], [], [], 0.1)
            
            if server_sock in readable:
                try:
                    data, addr = server_sock.recvfrom(1024)
                    received_command = data.decode().strip()
                    result = process_command(received_command)
                    
                    if result is not None:
                        robot_id, robot_command, orig_cmd = result
                        if robot_id in ROBOT_ADDRESSES:
                            robot_ip, robot_port = ROBOT_ADDRESSES[robot_id]
                            state = robot_states[robot_id]
                            
                            # Handle grab cooldown for robot 9
                            if robot_id == 9 and robot_command == "GRAB":
                                if state.is_in_cooldown:
                                    if current_time - state.cooldown_start_time >= 5.0:  # 5 second cooldown
                                        state.is_in_cooldown = False
                                        state.grab_attempts = 0
                                        # Send multiple RELEASE commands
                                        for _ in range(5):
                                            robot_sock.sendto("RELEASE".encode(), (robot_ip, robot_port))
                                            time.sleep(0.1)
                                    continue  # Skip processing this GRAB command during cooldown
                                
                                state.grab_attempts += 1
                                state.last_grab_time = current_time
                                if state.grab_attempts > 5:  # After 5 grab attempts, start cooldown
                                    state.is_in_cooldown = True
                                    state.cooldown_start_time = current_time
                                    print(f"Robot {robot_id} in cooldown after {state.grab_attempts} grab attempts")
                                    continue
                            
                            time_since_last = current_time - state.last_command_time
                            if (robot_command != state.last_command or 
                                (robot_command in ['FORWARD', 'BACKWARD'] and time_since_last > 0.2)):
                                
                                print(f"Sending to robot {robot_id}: {robot_command} (Grab attempts: {state.grab_attempts} | In cooldown: {state.is_in_cooldown})")
                                
                                if robot_id == 9:
                                    if robot_command == "GRAB":
                                        robot_sock.sendto("RELEASE".encode(), (robot_ip, robot_port))
                                    elif robot_command == "RELEASE":
                                        robot_sock.sendto("GRAB".encode(), (robot_ip, robot_port))
                                    else:
                                        robot_sock.sendto(robot_command.encode(), (robot_ip, robot_port))
                                else:
                                    robot_sock.sendto(robot_command.encode(), (robot_ip, robot_port))
                                    
                                state.last_command = robot_command
                                state.last_command_time = current_time
                                
                                if robot_command in ['LEFT', 'RIGHT']:
                                    state.last_stop_time = current_time + 1.1  
                except Exception as e:
                    print(f"Error processing command: {e}")
            
            # Handle timeouts and turning commands
            current_time = time.time()
            for robot_id, (robot_ip, robot_port) in ROBOT_ADDRESSES.items():
                state = robot_states[robot_id]
                
                # Send STOP after turning command completes
                if (state.last_stop_time > 0 and 
                    current_time >= state.last_stop_time and 
                    state.last_command in ['LEFT', 'RIGHT']):
                    
                    robot_sock.sendto("STOP".encode(), (robot_ip, robot_port))
                    state.last_stop_time = 0
                    state.last_command = "STOP"
        except socket.error as e:
            # Log socket errors but continue
            print(f"Socket error: {e}")
            time.sleep(0.1)  # Small delay to prevent tight loop on error
            
except KeyboardInterrupt:
    # Stop the robot and close the sockets on exit
    print("Stopping all robots...")
    for robot_id, (robot_ip, robot_port) in ROBOT_ADDRESSES.items():
        try:
            robot_sock.sendto("STOP".encode(), (robot_ip, robot_port))
            print(f"Sent STOP to robot {robot_id} at {robot_ip}:{robot_port}")
        except Exception as e:
            print(f"Error sending STOP to robot {robot_id}: {e}")
    robot_sock.close()
    server_sock.close()
    print("Server stopped")