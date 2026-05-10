# HOW_TO.md

## Configuring Robot Addresses

This guide explains how to get your robot's ArUco ID and IP address, and then configure them in `server.py`.

---

### 1. Get Your Robot's IP Address

On each EV3 robot, connect via SSH and run one of the following commands to find its IP address:

```bash
ifconfig
# or
ip a
```

Look for the `inet` address under your Wi-Fi interface (e.g., `wlan0`). It will look something like `192.168.X.Y`.

---

### 2. Get Your Robot's ArUco ID

Use the `detection.py` script to identify the ArUco ID of the marker attached to your robot:

1.  **Take a picture of your robot's ArUco marker** with a clear view (e.g., `robot1.png`, `robot2.png`). Ensure the marker is well-lit and not blurry.

2.  **Modify `detection.py`** to load your robot's image instead of `datatest.png`. For example, change line 4:

    ```python
    # ... existing code ...
    img = cv2.imread("robot1.png") # Change 'datatest.png' to your image file
    # ... existing code ...
    ```

3.  **Run `detection.py`:**

    ```bash
    python3 detection.py
    ```

    This will display the image with detected markers. The ID of the detected marker will be printed in the console (or you can visually confirm it if `drawDetectedMarkers` is used).

    **Important:** Note down the ID for each robot.

---

### 3. Update `server.py`

With the IP address and ArUco ID for each robot, update the `ROBOT_ADDRESSES` dictionary in your `server.py` file. This tells the server where to send commands for each specific robot.

Open `server.py` and modify the `ROBOT_ADDRESSES` dictionary. For example, if Robot 9 has IP `192.168.1.100` and Robot 11 has IP `192.168.1.101`:

```python
# ... existing code ...
ROBOT_ADDRESSES = {
    9: ("192.168.1.100", 8888),  # Robot with ArUco ID 9
    11: ("192.168.1.101", 8888), # Robot with ArUco ID 11
}
# ... existing code ...
```

Replace the example IPs and ports with your actual robot's IP addresses and the desired port (8888 is the default client listening port).

---

Once `server.py` is updated, you can proceed with running the entire system as described in `RUN_APP.md`.
