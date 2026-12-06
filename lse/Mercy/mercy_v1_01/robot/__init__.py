"""
PyBullet Robot Integration for Enhanced Mercy Architecture

This module provides realistic robot embodiment for testing the research-backed
Mercy learning system with PyBullet physics simulation.

Main Components:
- MercyRobotIntegration: Complete integration of Mercy with PyBullet
- PyBulletRobot: Differential drive robot with physics
- PyBulletEnvironment: Multi-task navigation environment
- RobotConfig: Configuration for robot parameters

Example Usage:
    from mercy_v1_01.patch.patch import EnhancedMercySystem
    from mercy_v1_01.robot import MercyRobotIntegration
    
    mercy = EnhancedMercySystem()
    integration = MercyRobotIntegration(mercy, gui=True)
    
    episode = integration.run_episode(task='navigate', max_steps=200)
    print(f"Success: {episode['success']}")
    
    integration.close()
"""

try:
    from .pybullet_robot import (
        MercyRobotIntegration,
        PyBulletRobot,
        PyBulletEnvironment,
        RobotConfig,
        PYBULLET_AVAILABLE
    )
    
    __all__ = [
        'MercyRobotIntegration',
        'PyBulletRobot',
        'PyBulletEnvironment',
        'RobotConfig',
        'PYBULLET_AVAILABLE'
    ]
    
except ImportError as e:
    import warnings
    warnings.warn(f"Could not import robot components: {e}")
    
    __all__ = []
    PYBULLET_AVAILABLE = False

__version__ = '1.0.0'
__author__ = 'Mercy Architecture Team'
