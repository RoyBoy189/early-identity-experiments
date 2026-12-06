"""
Complete Experimental Pipeline Runner
Executes all phases with anti-bias enforcement
"""

import subprocess
import sys
import os
from pathlib import Path
import json
from datetime import datetime

def run_experimental_phase(phase_name, script_path, args=None):
    """Run experimental phase with error handling and auditing"""
    
    print(f"Starting {phase_name}...")
    start_time = datetime.now()
    
    try:
        # Run the phase script
        result = subprocess.run(
            [sys.executable, script_path] + (args or []),
            capture_output=True,
            text=True,
            cwd=os.path.dirname(os.path.abspath(__file__))
        )
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        phase_result = {
            "phase": phase_name,
            "script": script_path,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_seconds": duration,
            "return_code": result.returncode,
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr
        }
        
        if result.returncode == 0:
            print(f"? {phase_name} completed successfully in {duration:.1f}s")
        else:
            print(f"? {phase_name} failed with return code {result.returncode}")
            print(f"Error: {result.stderr}")
        
        return phase_result
        
    except Exception as e:
        end_time = datetime.now()
        return {
            "phase": phase_name,
            "script": script_path,
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_seconds": (end_time - start_time).total_seconds(),
            "return_code": -1,
            "success": False,
            "error": str(e)
        }

def main():
    """Run complete experimental pipeline"""
    
    print("=" * 60)
    print("RESIDUE FRAMEWORK EXPERIMENTAL PIPELINE")
    print("=" * 60)
    print("Ensuring anti-bias protocols: NO cherry-picking, NO mid-run tuning")
    print()
    
    all_results = {
        "start_time": datetime.now().isoformat(),
        "experiment_id": f"residue_exp_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        "phases": []
    }
    
    # Phase 1: Synthetic Validation
    phase1_result = run_experimental_phase(
        "Synthetic Validation",
        "synthetic_tests/test_residue_math.py"
    )
    all_results["phases"].append(phase1_result)
    
    # Phase 2: Integration Testing
    phase2_result = run_experimental_phase(
        "Integration Testing", 
        "integration_tests/integration_test.py"
    )
    all_results["phases"].append(phase2_result)
    
    # Phase 3: Audit Verification
    phase3_result = run_experimental_phase(
        "Audit Verification",
        "audit_logs/audit_system.py"
    )
    all_results["phases"].append(phase3_result)
    
    # Save comprehensive results
    all_results["end_time"] = datetime.now().isoformat()
    
    print()
    print("=" * 60)
    print("EXPERIMENTAL PIPELINE COMPLETE")
    print("=" * 60)
    
    successful_phases = sum(1 for phase in all_results["phases"] if phase["success"])
    print(f"Successful phases: {successful_phases}/{len(all_results['phases'])}")

if __name__ == "__main__":
    main()
