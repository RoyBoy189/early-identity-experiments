"""
PyBullet Robot Integration for Enhanced Mercy Architecture (patch.py)

Integrates the research-backed Mercy system with PyBullet physics simulation.
Provides realistic robot embodiment for testing UCB exploration, uncertainty
decomposition, transfer learning, and narrative identity construction.

Key Features:
- Differential drive mobile robot with realistic physics
- Sensor noise and uncertainty modeling
- Battery/energy management
- Obstacle avoidance and navigation
- Multi-task learning scenarios (navigate, fetch, clean)
- Integration with EnhancedMercySystem from patch.py
"""

import numpy as np
import time
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass
import sys
import os

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import pybullet as p
    import pybullet_data
    PYBULLET_AVAILABLE = True
except ImportError:
    print("WARNING: PyBullet not installed. Install with: pip install pybullet")
    PYBULLET_AVAILABLE = False


@dataclass
class RobotConfig:
    """Configuration for the simulated robot"""
    # Physical parameters
    wheel_radius: float = 0.05  # meters
    wheel_separation: float = 0.2  # meters
    max_wheel_velocity: float = 10.0  # rad/s
    robot_radius: float = 0.15  # meters
    robot_height: float = 0.1  # meters
    
    # Energy parameters
    battery_capacity: float = 100.0  # arbitrary units
    energy_drain_slow: float = 0.3  # per meter
    energy_drain_medium: float = 0.5  # per meter
    energy_drain_fast: float = 0.8  # per meter
    
    # Sensor parameters
    sensor_range: float = 5.0  # meters
    sensor_noise_std: float = 0.05  # 5cm noise
    position_noise_std: float = 0.02  # 2cm localization noise
    
    # Action mapping
    action_speeds: Dict[int, float] = None  # 0=slow, 1=medium, 2=fast
    
    def __post_init__(self):
        if self.action_speeds is None:
            self.action_speeds = {
                0: 0.3,  # slow
                1: 0.6,  # medium
                2: 1.0   # fast
            }


class PyBulletRobot:
    """
    Differential drive robot in PyBullet with realistic physics
    """
    
    def __init__(self, client: int, start_pos: List[float] = None, 
                 config: RobotConfig = None):
        """
        Initialize robot in PyBullet
        
        Args:
            client: PyBullet client ID
            start_pos: Starting position [x, y, z]
            config: Robot configuration
        """
        if not PYBULLET_AVAILABLE:
            raise RuntimeError("PyBullet not available")
        
        self.client = client
        self.config = config or RobotConfig()
        
        if start_pos is None:
            start_pos = [0, 0, 0.1]
        
        # Create robot body (box chassis)
        collision_shape = p.createCollisionShape(
            p.GEOM_BOX, 
            halfExtents=[0.15, 0.1, self.config.robot_height/2],
            physicsClientId=client
        )
        visual_shape = p.createVisualShape(
            p.GEOM_BOX, 
            halfExtents=[0.15, 0.1, self.config.robot_height/2],
            rgbaColor=[0.3, 0.5, 0.8, 1.0],
            physicsClientId=client
        )
        
        self.body_id = p.createMultiBody(
            baseMass=2.0,
            baseCollisionShapeIndex=collision_shape,
            baseVisualShapeIndex=visual_shape,
            basePosition=start_pos,
            physicsClientId=client
        )
        
        # Add friction
        p.changeDynamics(
            self.body_id, -1, 
            lateralFriction=0.8,
            spinningFriction=0.1,
            rollingFriction=0.01,
            physicsClientId=client
        )
        
        # State tracking
        self.energy = self.config.battery_capacity
        self.last_position = np.array(start_pos[:2])
        self.distance_traveled = 0.0
        self.collisions = 0
        self.steps = 0
        
        # Current action
        self.current_action = 1  # medium speed
        
    def get_position(self) -> np.ndarray:
        """Get robot 2D position with sensor noise"""
        pos, _ = p.getBasePositionAndOrientation(self.body_id, physicsClientId=self.client)
        true_pos = np.array(pos[:2])
        
        # Add sensor noise
        noise = np.random.normal(0, self.config.position_noise_std, 2)
        return true_pos + noise
    
    def get_true_position(self) -> np.ndarray:
        """Get true position without noise (for ground truth)"""
        pos, _ = p.getBasePositionAndOrientation(self.body_id, physicsClientId=self.client)
        return np.array(pos[:2])
    
    def get_velocity(self) -> np.ndarray:
        """Get robot 2D velocity"""
        vel, _ = p.getBaseVelocity(self.body_id, physicsClientId=self.client)
        return np.array(vel[:2])
    
    def get_orientation(self) -> float:
        """Get robot yaw angle in radians"""
        _, orn = p.getBasePositionAndOrientation(self.body_id, physicsClientId=self.client)
        euler = p.getEulerFromQuaternion(orn)
        return euler[2]  # yaw
    
    def apply_action(self, action: int, goal_pos: np.ndarray = None, 
                    obstacles_info: List[Dict] = None, dt: float = 0.1):
        """
        Apply Mercy action with goal-directed navigation and obstacle avoidance
        
        Args:
            action: Action index (0=slow, 1=medium, 2=fast)
            goal_pos: Goal position to navigate toward
            obstacles_info: List of nearby obstacles
            dt: Time step
        """
        self.current_action = action
        self.steps += 1
        
        # Get target speed
        target_speed = self.config.action_speeds.get(action, 0.6)
        
        # Get current state
        current_pos = self.get_true_position()
        current_theta = self.get_orientation()
        
        # If we have a goal, navigate with obstacle avoidance
        if goal_pos is not None:
            # Calculate base goal direction
            dx_goal = goal_pos[0] - current_pos[0]
            dy_goal = goal_pos[1] - current_pos[1]
            distance_to_goal = np.sqrt(dx_goal*dx_goal + dy_goal*dy_goal)
            
            if distance_to_goal < 0.1:
                return  # Already at goal
            
            # Normalize goal direction
            goal_dir_x = dx_goal / distance_to_goal
            goal_dir_y = dy_goal / distance_to_goal
            
            # Add repulsive forces from obstacles (potential fields)
            repulsive_x = 0.0
            repulsive_y = 0.0
            
            if obstacles_info:
                obstacle_influence_radius = 2.0  # meters
                
                for obs in obstacles_info:
                    obs_pos = obs['position']
                    obs_dist = obs['distance']
                    
                    if obs_dist < obstacle_influence_radius:
                        # Repulsive force inversely proportional to distance
                        force_magnitude = (obstacle_influence_radius - obs_dist) / obstacle_influence_radius
                        force_magnitude = force_magnitude ** 2  # Stronger close-up
                        
                        # Direction away from obstacle
                        dx_rep = current_pos[0] - obs_pos[0]
                        dy_rep = current_pos[1] - obs_pos[1]
                        rep_dist = np.sqrt(dx_rep*dx_rep + dy_rep*dy_rep)
                        
                        if rep_dist > 0.01:
                            repulsive_x += (dx_rep / rep_dist) * force_magnitude
                            repulsive_y += (dy_rep / rep_dist) * force_magnitude
            
            # Combine attractive (goal) and repulsive (obstacles) forces
            attractive_weight = 1.0
            repulsive_weight = 2.5  # Obstacles have higher priority
            
            combined_x = attractive_weight * goal_dir_x + repulsive_weight * repulsive_x
            combined_y = attractive_weight * goal_dir_y + repulsive_weight * repulsive_y
            
            # Normalize combined direction
            combined_mag = np.sqrt(combined_x*combined_x + combined_y*combined_y)
            if combined_mag > 0.01:
                combined_x /= combined_mag
                combined_y /= combined_mag
            else:
                combined_x = goal_dir_x
                combined_y = goal_dir_y
            
            # Calculate desired heading
            desired_theta = np.arctan2(combined_y, combined_x)
            
            # Calculate angle difference
            angle_diff = desired_theta - current_theta
            
            # Normalize to [-π, π]
            while angle_diff > np.pi:
                angle_diff -= 2 * np.pi
            while angle_diff < -np.pi:
                angle_diff += 2 * np.pi
            
            # Apply torque to turn toward desired direction
            turn_strength = 40.0  # Increased for faster turning
            p.applyExternalTorque(
                self.body_id, -1,
                [0, 0, angle_diff * turn_strength],
                p.WORLD_FRAME,
                physicsClientId=self.client
            )
            
            # Apply forward force (stronger when aligned)
            alignment = np.cos(angle_diff)  # 1.0 when aligned, 0.0 when perpendicular
            forward_multiplier = 0.3 + 0.7 * max(0, alignment)  # 0.3 to 1.0
            
            # Much stronger force for better movement
            force_magnitude = target_speed * 400.0 * forward_multiplier  # Doubled from 200
            fx = combined_x * force_magnitude
            fy = combined_y * force_magnitude
            
            p.applyExternalForce(
                self.body_id, -1, 
                [fx, fy, 0],
                current_pos.tolist() + [0.1],
                p.WORLD_FRAME,
                physicsClientId=self.client
            )
        else:
            # No goal - just move forward in current direction
            fx = target_speed * np.cos(current_theta) * 200.0
            fy = target_speed * np.sin(current_theta) * 200.0
            
            p.applyExternalForce(
                self.body_id, -1, 
                [fx, fy, 0],
                current_pos.tolist() + [0.1],
                p.WORLD_FRAME,
                physicsClientId=self.client
            )
        
        # Update energy based on action
        new_pos = self.get_true_position()
        distance = np.linalg.norm(new_pos - self.last_position)
        self.distance_traveled += distance
        
        # Energy drain depends on action
        energy_drains = {
            0: self.config.energy_drain_slow,
            1: self.config.energy_drain_medium,
            2: self.config.energy_drain_fast
        }
        energy_cost = distance * energy_drains.get(action, self.config.energy_drain_medium)
        self.energy -= energy_cost
        self.energy = max(0.0, self.energy)
        
        self.last_position = new_pos
    
    def get_energy_level(self) -> str:
        """Get discrete energy level for Mercy context"""
        battery_pct = self.energy / self.config.battery_capacity
        
        if battery_pct < 0.3:
            return 'low'
        elif battery_pct < 0.7:
            return 'medium'
        else:
            return 'high'
    
    def get_energy_percentage(self) -> float:
        """Get normalized energy [0, 1]"""
        return self.energy / self.config.battery_capacity
    
    def recharge(self, amount: float = None):
        """Recharge battery"""
        if amount is None:
            self.energy = self.config.battery_capacity
        else:
            self.energy = min(self.config.battery_capacity, self.energy + amount)
    
    def reset(self, position: List[float] = None):
        """Reset robot state"""
        if position is None:
            position = [0, 0, 0.1]
        
        p.resetBasePositionAndOrientation(
            self.body_id, position, [0, 0, 0, 1],
            physicsClientId=self.client
        )
        p.resetBaseVelocity(
            self.body_id, [0, 0, 0], [0, 0, 0],
            physicsClientId=self.client
        )
        
        self.energy = self.config.battery_capacity
        self.last_position = np.array(position[:2])
        self.distance_traveled = 0.0
        self.collisions = 0
        self.steps = 0
    
    def check_collision(self, obstacles: List[int]) -> Dict:
        """
        Check collision with severity information
        
        Returns:
            Dict with collision details including severity
        """
        total_force = 0.0
        collision_count = 0
        max_force = 0.0
        
        for obs_id in obstacles:
            contact_points = p.getContactPoints(
                bodyA=self.body_id,
                bodyB=obs_id,
                physicsClientId=self.client
            )
            
            for point in contact_points:
                # Get normal force (index 9 in contact point tuple)
                normal_force = abs(point[9])
                total_force += normal_force
                max_force = max(max_force, normal_force)
                collision_count += 1
        
        if collision_count > 0:
            self.collisions += 1
        
        # Classify severity
        if total_force == 0:
            severity = 'none'
        elif total_force < 10:
            severity = 'light'
        elif total_force < 50:
            severity = 'moderate'
        else:
            severity = 'severe'
        
        return {
            'collision': collision_count > 0,
            'severity': severity,
            'force': total_force,
            'max_force': max_force,
            'count': collision_count
        }


class PyBulletEnvironment:
    """
    Environment for robot navigation with multiple tasks
    """
    
    def __init__(self, client: int, arena_size: float = 10.0):
        """
        Initialize environment
        
        Args:
            client: PyBullet client ID
            arena_size: Size of arena (meters)
        """
        if not PYBULLET_AVAILABLE:
            raise RuntimeError("PyBullet not available")
        
        self.client = client
        self.arena_size = arena_size
        
        # Environment objects
        self.obstacles = []
        self.goal_markers = {}
        
        # Task definitions
        self.tasks = {
            'navigate': {'goal': np.array([7.0, 7.0]), 'tolerance': 1.0, 'color': [0.2, 0.8, 0.2, 1.0]},
            'fetch': {'goal': np.array([4.0, 6.0]), 'tolerance': 0.8, 'color': [0.8, 0.8, 0.2, 1.0]},
            'clean': {'goal': np.array([6.0, 4.0]), 'tolerance': 0.8, 'color': [0.2, 0.2, 0.8, 1.0]}
        }
        
        self.current_task = 'navigate'
        
    def setup_arena(self, num_obstacles: int = 3):
        """Setup arena with obstacles"""
        # Clear old obstacles
        for obs_id in self.obstacles:
            p.removeBody(obs_id, physicsClientId=self.client)
        self.obstacles = []
        
        # Create obstacles (avoid start and goal areas)
        for i in range(num_obstacles):
            # Random position
            angle = np.random.uniform(0, 2 * np.pi)
            distance = np.random.uniform(2.0, 4.5)
            obs_x = distance * np.cos(angle)
            obs_y = distance * np.sin(angle)
            
            # Create cylinder obstacle
            collision_shape = p.createCollisionShape(
                p.GEOM_CYLINDER, radius=0.4, height=0.5,
                physicsClientId=self.client
            )
            visual_shape = p.createVisualShape(
                p.GEOM_CYLINDER, radius=0.4, length=0.5,
                rgbaColor=[0.8, 0.3, 0.3, 1.0],
                physicsClientId=self.client
            )
            
            obs_id = p.createMultiBody(
                baseMass=0,  # Static
                baseCollisionShapeIndex=collision_shape,
                baseVisualShapeIndex=visual_shape,
                basePosition=[obs_x, obs_y, 0.25],
                physicsClientId=self.client
            )
            
            self.obstacles.append(obs_id)
    
    def setup_goal_markers(self):
        """Create visual markers for all task goals"""
        for task_name, task_info in self.tasks.items():
            if task_name in self.goal_markers:
                p.removeBody(self.goal_markers[task_name], physicsClientId=self.client)
            
            goal_pos = task_info['goal']
            color = task_info['color']
            
            visual_shape = p.createVisualShape(
                p.GEOM_SPHERE, radius=0.3,
                rgbaColor=color,
                physicsClientId=self.client
            )
            
            marker_id = p.createMultiBody(
                baseMass=0,
                baseVisualShapeIndex=visual_shape,
                basePosition=goal_pos.tolist() + [0.3],
                physicsClientId=self.client
            )
            
            self.goal_markers[task_name] = marker_id
    
    def set_task(self, task_name: str):
        """Set current task"""
        if task_name in self.tasks:
            self.current_task = task_name
    
    def get_goal_position(self) -> np.ndarray:
        """Get current goal position"""
        return self.tasks[self.current_task]['goal']
    
    def check_goal_reached(self, robot_pos: np.ndarray) -> bool:
        """Check if robot reached current goal"""
        goal_pos = self.tasks[self.current_task]['goal']
        tolerance = self.tasks[self.current_task]['tolerance']
        
        distance = np.linalg.norm(robot_pos - goal_pos)
        return distance < tolerance
    
    def get_obstacle_info(self, robot_pos: np.ndarray, sensor_range: float) -> List[Dict]:
        """Get obstacle information within sensor range"""
        obstacles_info = []
        
        for obs_id in self.obstacles:
            obs_pos, _ = p.getBasePositionAndOrientation(obs_id, physicsClientId=self.client)
            obs_pos_2d = np.array(obs_pos[:2])
            
            distance = np.linalg.norm(obs_pos_2d - robot_pos)
            
            if distance < sensor_range:
                obstacles_info.append({
                    'position': obs_pos_2d,
                    'distance': distance,
                    'radius': 0.4
                })
        
        return obstacles_info
    
    def discretize_location(self, position: np.ndarray) -> int:
        """Convert continuous position to discrete location (0-4)"""
        # Divide arena into 5 regions
        x, y = position
        
        # Simple grid discretization
        grid_x = int(np.clip(x / (self.arena_size / 3), 0, 2))
        grid_y = int(np.clip(y / (self.arena_size / 3), 0, 2))
        
        location = grid_x + grid_y * 2
        return min(4, location)


class MercyRobotIntegration:
    """
    Complete integration of Enhanced Mercy System with PyBullet robot
    """
    
    def __init__(self, mercy_system, gui: bool = True, 
                 robot_config: RobotConfig = None):
        """
        Initialize integration
        
        Args:
            mercy_system: EnhancedMercySystem or FullEnhancedMercySystem instance
            gui: Use GUI visualization
            robot_config: Robot configuration
        """
        if not PYBULLET_AVAILABLE:
            raise RuntimeError("PyBullet not available. Install with: pip install pybullet")
        
        self.mercy = mercy_system
        self.robot_config = robot_config or RobotConfig()
        
        # Initialize PyBullet
        if gui:
            self.client = p.connect(p.GUI)
            p.configureDebugVisualizer(p.COV_ENABLE_GUI, 0)
        else:
            self.client = p.connect(p.DIRECT)
        
        p.setAdditionalSearchPath(pybullet_data.getDataPath())
        p.setGravity(0, 0, -9.81, physicsClientId=self.client)
        p.setTimeStep(0.01, physicsClientId=self.client)
        
        # Load ground plane
        self.plane_id = p.loadURDF("plane.urdf", physicsClientId=self.client)
        
        # Initialize robot and environment
        self.robot = PyBulletRobot(self.client, config=self.robot_config)
        self.environment = PyBulletEnvironment(self.client)
        
        # Setup environment
        self.environment.setup_arena(num_obstacles=3)
        self.environment.setup_goal_markers()
        
        # Episode tracking
        self.episode_count = 0
        self.episode_data = []
        
        print("Mercy-Robot Integration initialized")
        print(f"  PyBullet client: {self.client}")
        print(f"  Robot config: {self.robot_config}")
    
    def build_mercy_context(self) -> Dict:
        """Build Mercy context from robot state"""
        robot_pos = self.robot.get_position()
        
        context = {
            'location': self.environment.discretize_location(robot_pos),
            'energy_level': self.robot.get_energy_level(),
            'task': self.environment.current_task
        }
        
        return context
    
    def compute_outcome(self, old_pos: np.ndarray, new_pos: np.ndarray,
                       action: int, old_energy: float) -> Dict:
        """
        Compute outcome from robot state change with enhanced metrics
        
        Args:
            old_pos: Previous position
            new_pos: New position
            action: Action taken
            old_energy: Energy before action
            
        Returns:
            Dict with comprehensive outcome information
        """
        # Check goal reached
        goal_reached = self.environment.check_goal_reached(new_pos)
        
        # Check collision with severity
        collision_info = self.robot.check_collision(self.environment.obstacles)
        
        # Check progress toward goal
        goal_pos = self.environment.get_goal_position()
        old_dist = np.linalg.norm(old_pos - goal_pos)
        new_dist = np.linalg.norm(new_pos - goal_pos)
        progress = old_dist - new_dist
        
        # Energy efficiency
        new_energy = self.robot.get_energy_percentage()
        energy_used_this_step = old_energy - new_energy
        energy_efficiency = progress / max(energy_used_this_step, 0.001)
        
        # Path efficiency (straight line vs actual distance)
        straight_line_dist = np.linalg.norm(new_pos - old_pos)
        actual_dist = self.robot.distance_traveled - getattr(self, '_last_distance', 0.0)
        path_efficiency = straight_line_dist / max(actual_dist, 0.001)
        self._last_distance = self.robot.distance_traveled
        
        # Multi-criteria success
        # Goal reached is always success
        # OR good progress with acceptable collision and efficiency
        success = (
            goal_reached or
            (progress > 0.05 and  # Made progress (reduced from 0.3)
             collision_info['severity'] in ['none', 'light'] and  # No severe collision
             energy_efficiency > 0.3 and  # Reasonable energy use
             path_efficiency > 0.5)  # Not too circuitous
        )
        
        outcome = {
            'success': success,
            'goal_reached': goal_reached,
            'collision': collision_info,  # Now a dict with severity
            'progress': progress,
            'distance_to_goal': new_dist,
            'energy_remaining': new_energy,
            'energy_efficiency': energy_efficiency,
            'path_efficiency': path_efficiency
        }
        
        return outcome
    
    def run_episode(self, task: str = 'navigate', max_steps: int = 200,
                   visualize: bool = True) -> Dict:
        """
        Run one episode with Mercy controlling the robot
        
        Args:
            task: Task name ('navigate', 'fetch', 'clean')
            max_steps: Maximum steps per episode
            visualize: Show visualization
        
        Returns:
            Episode data dictionary
        """
        self.episode_count += 1
        
        # Reset environment
        self.robot.reset()
        self.environment.set_task(task)
        
        # Episode data
        episode = {
            'episode': self.episode_count,
            'task': task,
            'steps': [],
            'success': False,
            'total_reward': 0.0,
            'distance_traveled': 0.0,
            'collisions': 0,
            'energy_used': 0.0
        }
        
        initial_energy = self.robot.get_energy_percentage()
        
        for step in range(max_steps):
            # Get current state
            old_pos = self.robot.get_position()
            old_energy = self.robot.get_energy_percentage()
            context = self.build_mercy_context()
            
            # Mercy decides action
            action, reason = self.mercy.decide(context, frustration=0.0)
            
            # Get obstacle information for avoidance
            obstacles_info = self.environment.get_obstacle_info(
                old_pos, 
                sensor_range=self.robot.config.sensor_range
            )
            
            # Apply action with goal position and obstacle avoidance
            goal_pos = self.environment.get_goal_position()
            self.robot.apply_action(action, goal_pos=goal_pos, 
                                   obstacles_info=obstacles_info, dt=0.1)
            
            # Step physics
            for _ in range(10):  # 10 physics steps per action
                p.stepSimulation(physicsClientId=self.client)
                if visualize:
                    time.sleep(0.001)
            
            # Get new state
            new_pos = self.robot.get_position()
            
            # Compute outcome with enhanced metrics
            outcome = self.compute_outcome(old_pos, new_pos, action, old_energy)
            
            # Mercy learns
            self.mercy.learn(context, action, outcome, learning_type='experience')
            
            # Record step
            episode['steps'].append({
                'step': step,
                'context': context,
                'action': action,
                'reason': reason,
                'outcome': outcome,
                'position': new_pos.tolist()
            })
            
            # Update episode stats
            if outcome['success']:
                episode['total_reward'] += 1.0
            if outcome['collision']:
                episode['total_reward'] -= 0.5
            
            # Check termination
            if outcome['goal_reached']:
                episode['success'] = True
                print(f"  Goal reached at step {step}!")
                break
            
            if self.robot.get_energy_percentage() < 0.05:
                print(f"  Energy depleted at step {step}")
                break
        
        # Final stats
        episode['distance_traveled'] = self.robot.distance_traveled
        episode['collisions'] = self.robot.collisions
        episode['energy_used'] = initial_energy - self.robot.get_energy_percentage()
        episode['total_steps'] = len(episode['steps'])
        
        self.episode_data.append(episode)
        
        return episode
    
    def run_curriculum(self, num_episodes: int = 10, visualize: bool = True) -> List[Dict]:
        """
        Run curriculum learning across multiple episodes
        
        Args:
            num_episodes: Number of episodes to run
            visualize: Show visualization
        
        Returns:
            List of episode data
        """
        tasks = ['navigate', 'fetch', 'clean']
        results = []
        
        print(f"\nRunning {num_episodes} episodes with curriculum learning...")
        print("=" * 80)
        
        for i in range(num_episodes):
            # Cycle through tasks
            task = tasks[i % len(tasks)]
            
            print(f"\nEpisode {i+1}/{num_episodes}: Task={task}")
            
            episode = self.run_episode(task=task, max_steps=200, visualize=visualize)
            
            print(f"  Steps: {episode['total_steps']}")
            print(f"  Success: {episode['success']}")
            print(f"  Reward: {episode['total_reward']:.2f}")
            print(f"  Distance: {episode['distance_traveled']:.2f}m")
            print(f"  Collisions: {episode['collisions']}")
            print(f"  Energy used: {episode['energy_used']*100:.1f}%")
            
            results.append(episode)
        
        return results
    
    def get_statistics(self) -> Dict:
        """Get overall statistics"""
        if not self.episode_data:
            return {}
        
        success_rate = np.mean([ep['success'] for ep in self.episode_data])
        avg_steps = np.mean([ep['total_steps'] for ep in self.episode_data])
        avg_reward = np.mean([ep['total_reward'] for ep in self.episode_data])
        avg_collisions = np.mean([ep['collisions'] for ep in self.episode_data])
        
        return {
            'episodes': len(self.episode_data),
            'success_rate': success_rate,
            'avg_steps': avg_steps,
            'avg_reward': avg_reward,
            'avg_collisions': avg_collisions,
            'mercy_stats': self.mercy.get_self_report() if hasattr(self.mercy, 'get_self_report') else {}
        }
    
    def close(self):
        """Clean up PyBullet"""
        p.disconnect(physicsClientId=self.client)


# ============================================================================
# DEMO AND TESTING
# ============================================================================

if __name__ == "__main__":
    if not PYBULLET_AVAILABLE:
        print("ERROR: PyBullet not installed")
        print("Install with: pip install pybullet")
        sys.exit(1)
    
    # Import Mercy system
    try:
        from patch.patch import EnhancedMercySystem
    except ImportError:
        print("ERROR: Could not import EnhancedMercySystem from patch.py")
        print("Make sure patch.py is in the patch/ directory")
        sys.exit(1)
    
    print("=" * 80)
    print("PYBULLET ROBOT INTEGRATION FOR ENHANCED MERCY")
    print("=" * 80)
    
    # Initialize Mercy system
    print("\nInitializing Enhanced Mercy System...")
    mercy = EnhancedMercySystem()
    
    # Initialize robot integration
    print("Initializing PyBullet Robot Integration...")
    integration = MercyRobotIntegration(mercy, gui=True)
    
    try:
        # Run curriculum
        results = integration.run_curriculum(num_episodes=5, visualize=True)
        
        # Print statistics
        print("\n" + "=" * 80)
        print("FINAL STATISTICS")
        print("=" * 80)
        
        stats = integration.get_statistics()
        print(f"\nEpisodes: {stats['episodes']}")
        print(f"Success Rate: {stats['success_rate']*100:.1f}%")
        print(f"Average Steps: {stats['avg_steps']:.1f}")
        print(f"Average Reward: {stats['avg_reward']:.2f}")
        print(f"Average Collisions: {stats['avg_collisions']:.2f}")
        
        if 'mercy_stats' in stats and stats['mercy_stats']:
            print("\nMercy System Stats:")
            for key, value in stats['mercy_stats'].items():
                if isinstance(value, dict):
                    print(f"  {key}:")
                    for k, v in value.items():
                        print(f"    {k}: {v}")
                else:
                    print(f"  {key}: {value}")
        
    finally:
        integration.close()
    
    print("\n" + "=" * 80)
    print("DEMO COMPLETE")
    print("=" * 80)
