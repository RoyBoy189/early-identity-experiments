#!/usr/bin/env python3
"""
Mercy AI System - Main Entry Point
==================================

This is the main entry point for the Mercy AI prototype.
It initializes all components and starts the user interface.

Author: Solo Developer
Philosophy: Tabula Rasa, Emergent Intelligence
"""

import sys
import os
import json
import logging
from datetime import datetime

# Add the current directory to Python path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Import Mercy components
try:
    from Main_Orchestrator import MercyEngine
    from User_Interface import UserInterface
    from config import *
except ImportError as e:
    print(f"Error importing Mercy components: {e}")
    print("Please ensure all .txt files are in the same directory")
    sys.exit(1)

def setup_logging():
    """Setup logging for the Mercy system"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('mercy_system.log'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger('Mercy')

def load_config():
    """Load and validate configuration"""
    try:
        # Configuration is imported from config.txt
        print(f"Mercy System Configuration:")
        print(f"  - Version: {VERSION}")
        print(f"  - Learning Rate: {REINFORCE_LEARNING_RATE}")
        print(f"  - Policy Hidden Size: {POLICY_HIDDEN_SIZE}")
        print(f"  - Questioning Threshold: {QUESTIONING_THRESHOLD}")
        print(f"  - Deep Analysis Interval: {DEEP_ANALYSIS_INTERVAL}")
        return True
    except Exception as e:
        print(f"Configuration error: {e}")
        return False

def check_dependencies():
    """Check if all required files exist"""
    required_files = [
        'mercy_initial_persona.json',
        'seed.txt',
        'Main_Orchestrator.txt',
        'User_Interface.txt',
        'config.txt',
        'scarmemory',
        'policy.txt',
        'Stateencoder.txt',
        'ASEconflictengine.txt',
        'REINFORCE.txt',
        'LFS.txt',
        'BTEvolutionEngine.txt',
        'SequentialLearningManager.txt',
        'seed_persona.txt'
    ]
    
    missing_files = []
    for file in required_files:
        if not os.path.exists(file):
            missing_files.append(file)
    
    if missing_files:
        print("Missing required files:")
        for file in missing_files:
            print(f"  - {file}")
        return False
    
    print("All required files found ✓")
    return True

def initialize_mercy():
    """Initialize the Mercy AI system"""
    try:
        print("\n" + "="*60)
        print("MERCY AI SYSTEM - INITIALIZATION")
        print("="*60)
        
        # Create Mercy Engine
        print("Creating Mercy Engine...")
        mercy_engine = MercyEngine()
        
        # Initialize the system
        print("Initializing system components...")
        mercy_engine.initialize()
        
        print("Mercy AI System initialized successfully! ✓")
        return mercy_engine
        
    except Exception as e:
        print(f"Error initializing Mercy: {e}")
        return None

def main():
    """Main entry point for the Mercy AI system"""
    print("Starting Mercy AI System...")
    
    # Setup logging
    logger = setup_logging()
    logger.info("Mercy AI System starting")
    
    # Check dependencies
    if not check_dependencies():
        print("❌ Missing required files. Please ensure all components are present.")
        sys.exit(1)
    
    # Load configuration
    if not load_config():
        print("❌ Configuration error. Please check config.txt")
        sys.exit(1)
    
    # Initialize Mercy
    mercy_engine = initialize_mercy()
    if not mercy_engine:
        print("❌ Failed to initialize Mercy AI System")
        sys.exit(1)
    
    # Create and start user interface
    try:
        print("\n" + "="*60)
        print("🎮 MERCY AI - USER INTERFACE")
        print("="*60)
        print("Type 'help' for available commands")
        print("Type 'quit' to exit")
        print("="*60)
        
        ui = UserInterface(mercy_engine)
        ui.run()
        
    except KeyboardInterrupt:
        print("\n\n🛑 Mercy AI System interrupted by user")
    except Exception as e:
        print(f"\n❌ Error in user interface: {e}")
        logger.error(f"UI Error: {e}")
    finally:
        # Cleanup
        try:
            mercy_engine.shutdown()
            print("✅ Mercy AI System shutdown complete")
        except Exception as e:
            print(f"⚠️ Error during shutdown: {e}")

if __name__ == "__main__":
    main() 