#!/usr/bin/env python3
import pygame
import socket
import math
import sys
from collections import defaultdict

# Initialize pygame
pygame.init()

# Screen dimensions
WINDOW_WIDTH = 800
WINDOW_HEIGHT = 600

# Colors
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GRAY = (200, 200, 200)
RED = (255, 0, 0)
GREEN = (0, 200, 0)
BLUE = (0, 100, 255)


JOYSTICK_RADIUS = 100
KNOB_RADIUS = 40
joystick_pos = [WINDOW_WIDTH // 4, WINDOW_HEIGHT // 2]
knob_pos = [joystick_pos[0], joystick_pos[1]]
dragging = False


screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
pygame.display.set_caption("Robot Controller")
font = pygame.font.SysFont('Arial', 24)


selected_robot = 9
robot_9_rect = pygame.Rect(50, 50, 200, 40)
robot_11_rect = pygame.Rect(50, 100, 200, 40)


grab_rect = pygame.Rect(WINDOW_WIDTH - 250, WINDOW_HEIGHT - 100, 100, 80)
release_rect = pygame.Rect(WINDOW_WIDTH - 120, WINDOW_HEIGHT - 100, 100, 80)


ROBOT_ADDRESSES = {
    9: ("192.168.58.178", 8888),  # Robot with ArUco ID 9
    11: ("192.168.58.133", 8888),  # Robot with ArUco ID 11
}


robot_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
robot_sock.setblocking(False)

n
last_command_times = defaultdict(float)
last_command = None
COMMAND_COOLDOWN = 0.1 

def draw_joystick():

    pygame.draw.circle(screen, GRAY, joystick_pos, JOYSTICK_RADIUS, 2)

    pygame.draw.circle(screen, BLUE, (int(knob_pos[0]), int(knob_pos[1])), KNOB_RADIUS)

def send_command(robot_id, command):

    global last_command
    
    if command == last_command:
        return
        
    current_time = time.time()
    if current_time - last_command_times[robot_id] < COMMAND_COOLDOWN:
        return
        
    if robot_id not in ROBOT_ADDRESSES:
        print(f"Error: Unknown robot ID {robot_id}")
        return
        
    robot_ip, robot_port = ROBOT_ADDRESSES[robot_id]
    message = f"{command}"
    try:
        robot_sock.sendto(message.encode(), (robot_ip, robot_port))
        print(f"Sent to robot {robot_id} at {robot_ip}:{robot_port}: {command}")
        last_command_times[robot_id] = current_time
        last_command = command
    except Exception as e:
        print(f"Error sending to robot {robot_id}: {e}")

def main():
    global selected_robot, knob_pos, dragging
    
    print("Starting virtual joystick controller")
    print("Click and drag the blue circle to control the robot")
    
    clock = pygame.time.Clock()
    running = True
    
    try:
        while running:
            mouse_pos = pygame.mouse.get_pos()
            mouse_clicked = pygame.mouse.get_pressed()
            

            if mouse_clicked[0]:  
                if not dragging:

                    dx = mouse_pos[0] - knob_pos[0]
                    dy = mouse_pos[1] - knob_pos[1]
                    if dx*dx + dy*dy <= KNOB_RADIUS*KNOB_RADIUS:
                        dragging = True
            else:
                dragging = False

                if knob_pos != joystick_pos:
                    dx = joystick_pos[0] - knob_pos[0]
                    dy = joystick_pos[1] - knob_pos[1]
                    dist = math.sqrt(dx*dx + dy*dy)
                    if dist < 1:
                        knob_pos = list(joystick_pos)
                    else:
                        knob_pos[0] += dx * 0.2
                        knob_pos[1] += dy * 0.2
            

            if dragging:
                dx = mouse_pos[0] - joystick_pos[0]
                dy = mouse_pos[1] - joystick_pos[1]
                dist = math.sqrt(dx*dx + dy*dy)
                
                if dist > JOYSTICK_RADIUS:

                    dx = (dx / dist) * JOYSTICK_RADIUS
                    dy = (dy / dist) * JOYSTICK_RADIUS
                    knob_pos[0] = joystick_pos[0] + dx
                    knob_pos[1] = joystick_pos[1] + dy
                else:
                    knob_pos = list(mouse_pos)
                

                dx = knob_pos[0] - joystick_pos[0]
                dy = knob_pos[1] - joystick_pos[1]
                angle = math.degrees(math.atan2(dy, dx))
                distance = math.sqrt(dx*dx + dy*dy) / JOYSTICK_RADIUS
                
                if distance > 0.2: 
                    if -45 <= angle <= 45: 
                        send_command(selected_robot, "RIGHT")
                    elif 45 < angle < 135: 
                        send_command(selected_robot, "BACKWARD")
                    elif -135 <= angle <= -45: 
                        send_command(selected_robot, "FORWARD")
                    else:                
                        send_command(selected_robot, "LEFT")
                else:
                    send_command(selected_robot, "STOP")
            

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN:

                    if robot_9_rect.collidepoint(event.pos):
                        selected_robot = 9
                        print(f"Selected robot: {selected_robot}")
                    elif robot_11_rect.collidepoint(event.pos):
                        selected_robot = 11
                        print(f"Selected robot: {selected_robot}")

                    elif grab_rect.collidepoint(event.pos):
                        send_command(selected_robot, "GRAB")
                    elif release_rect.collidepoint(event.pos):
                        send_command(selected_robot, "RELEASE")
            

            screen.fill(WHITE)
            

            draw_joystick()
            

            pygame.draw.rect(screen, GREEN if selected_robot == 9 else GRAY, robot_9_rect)
            pygame.draw.rect(screen, GREEN if selected_robot == 11 else GRAY, robot_11_rect)

            pygame.draw.rect(screen, RED, grab_rect)
            pygame.draw.rect(screen, GREEN, release_rect)

            text = font.render("Robot 9", True, BLACK)
            screen.blit(text, (robot_9_rect.x + 10, robot_9_rect.y + 10))
            
            text = font.render("Robot 11", True, BLACK)
            screen.blit(text, (robot_11_rect.x + 10, robot_11_rect.y + 10))
            
            text = font.render("GRAB", True, WHITE)
            screen.blit(text, (grab_rect.x + 20, grab_rect.y + 30))
            
            text = font.render("RELEASE", True, BLACK)
            screen.blit(text, (release_rect.x + 10, release_rect.y + 30))

            instructions = [
                "INSTRUCTIONS:",
                "1. Click and drag the blue circle to move the robot",
                "2. Click the GRAB/RELEASE buttons to control the gripper",
                "3. Select which robot to control with the buttons above",
                "4. Close the window to exit"
            ]
            
            for i, line in enumerate(instructions):
                text = font.render(line, True, BLACK)
                screen.blit(text, (50, 200 + i * 30))
            

            status_text = f"Controlling Robot: {selected_robot}"
            text = font.render(status_text, True, BLACK)
            screen.blit(text, (50, 160))
            
            pygame.display.flip()
            clock.tick(60)
                
    except Exception as e:
        print(f"Error: {e}")
    finally:
        pygame.quit()
        try:
            robot_sock.close()
        except:
            pass

if __name__ == "__main__":
    import time
    main()
