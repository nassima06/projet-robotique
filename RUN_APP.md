# RUN_APP.md

## Robot Vision & Control System: Run Guide

---

## 1. Prerequisites

- All devices (vision computer and robots) must be on the same WiFi network.
- Each robot must have an EV3 brick running ev3dev, with two motors (A and D) and optionally a gripper.
- Attach an ArUco marker to each robot:
  - Robot 1: Marker ID **9**
  - Robot 2: Marker ID **11**
- Update the IP addresses in `server.py` to match your robots if needed.

---

## 2. Install Dependencies

### On the Vision System Computer

```bash
pip install opencv-python numpy
```

### On Each EV3 Robot

```bash
sudo apt-get update
sudo apt-get install python3-pip
sudo pip3 install python-ev3dev2
```

---

## 4. Running the System

### A. On the Vision System Computer

1. **Start the server:**

   ```bash
   python3 server.py
   ```

   - This will listen for commands from the vision system and forward them to the correct robot.

2. **Start the receiver (vision):**
   ```bash
   python3 receiver.py
   ```
   - This will open a window showing the camera feed, detect balls and robots, and send movement commands.

---

### B. On Each Robot

1. **Copy `robot_client.py` to the robot.**
2. **Run the client:**
   ```bash
   python3 robot_client.py
   ```
   - The robot will now listen for UDP commands and act accordingly.

---

## 5. Stopping the System

- To stop the robots safely, press **Ctrl+C** on the robot's terminal.
- To stop the vision or server, press **Ctrl+C** in their respective terminals.

---

## 6. Troubleshooting

- **No movement?**

  - Check network connectivity and IP addresses.
  - Make sure the correct marker is attached to each robot.
  - Ensure all scripts are running and no errors are shown.

- **Robot spins too much or not enough?**

  - Adjust the rotation speed in `robot_client.py`.
  - Adjust the angle threshold in `receiver.py`.

- **Vision not detecting markers?**
  - Ensure good lighting and clear camera view.
  - Print markers at a suitable size (at least 5cm x 5cm).

---

## 7. Customization

- To add more robots, print new markers and add their IDs and IPs to `server.py`.
- To add a gripper, implement the `"GRAB"` command in `robot_client.py`.

---

**You're ready to go!**
