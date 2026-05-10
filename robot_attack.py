# This code must be inserted on the robot's storage

#!/usr/bin/env python3
import socket
from ev3dev2.motor import LargeMotor, OUTPUT_A, OUTPUT_D, SpeedPercent, MediumMotor, OUTPUT_C
from time import sleep
from ev3dev2.sensor.lego import GyroSensor
from ev3dev2.sensor import INPUT_3 

# -----------------------------
# Hardware Configuration
# -----------------------------
left_motor = LargeMotor(OUTPUT_A)
right_motor = LargeMotor(OUTPUT_D)

gyro = GyroSensor(INPUT_3)

gripper_motor = MediumMotor(OUTPUT_C) # Assuming gripper is on OUTPUT_C

# -----------------------------
# Network Configuration
# -----------------------------
ROBOT_IP = "0.0.0.0" 
ROBOT_PORT = 8888      # Must match the port in server.py

# -----------------------------
# Command Handling 
# -----------------------------
def handle_command(cmd):
    print("Received command: " + str(cmd))
    if cmd == "FORWARD":
        left_motor.on(SpeedPercent(30))
        right_motor.on(SpeedPercent(30))
    elif cmd == "BACKWARD":
        left_motor.on(SpeedPercent(-30))
        right_motor.on(SpeedPercent(-30))
    elif cmd == "LEFT":
        # Small left turn
        left_motor.on_for_seconds(SpeedPercent(-30), 1, block=False)
        right_motor.on_for_seconds(SpeedPercent(30), 1)
        left_motor.off()
        right_motor.off()
    elif cmd == "RIGHT":
        # Small right turn
        left_motor.on_for_seconds(SpeedPercent(30), 1, block=False)
        right_motor.on_for_seconds(SpeedPercent(-30), 1)
        left_motor.off()
        right_motor.off()
    elif cmd == "STOP":
        left_motor.off()
        right_motor.off()
    elif cmd == "GRAB":
        print("GRAB command received: Closing gripper.")
        gripper_motor.on_for_degrees(SpeedPercent(-100), 90) 
        left_motor.off()
        right_motor.off()
    elif cmd == "RELEASE": 
        print("RELEASE command received: Opening gripper.")
        gripper_motor.on_for_degrees(SpeedPercent(50), 90) 
        left_motor.off()
        right_motor.off()
    elif cmd == "SEARCH":
        left_motor.on_for_seconds(SpeedPercent(-5), 0.2, block=False)
        right_motor.on_for_seconds(SpeedPercent(5), 0.2)
        left_motor.off()
        right_motor.off()
    elif cmd == "PREPARE":
        gripper_motor.on_for_degrees(SpeedPercent(50), 10)
        left_motor.off()
        right_motor.off()
    else:
        print("Unknown command: " + str(cmd) + ". Stopping motors for safety.")
        left_motor.off()
        right_motor.off()

# -----------------------------
# Main Loop
# -----------------------------
def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((ROBOT_IP, ROBOT_PORT))
    print("Listening for commands on " + str(ROBOT_IP) + ":" + str(ROBOT_PORT) + " ...")
    try:
        while True:
            try:
                data, addr = sock.recvfrom(1024)
                cmd = data.decode().strip().upper()
                handle_command(cmd)
            except Exception as e:
                print("Error receiving or handling command: " + str(e))
                left_motor.off()
                right_motor.off()
                sleep(0.1)
    except KeyboardInterrupt:
        print("Shutting down.")
    finally:
        left_motor.off()
        right_motor.off()
        sock.close()

if __name__ == "__main__":
    main() 