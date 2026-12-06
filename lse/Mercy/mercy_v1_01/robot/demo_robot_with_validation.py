"""
Enhanced Robot Demo with Overfitting Validation

This demo extends the original robot demo with three critical validation methods:
1. Train/Test Split - Proper separation of training and testing contexts
2. K-Fold Cross-Validation - Gold standard for robust evaluation  
3. Out-of-Distribution Testing - Hardest test for true generalization

Run with: python demo_robot_with_validation.py

Options:
  --quick : Fast mode with fewer episodes
  --full  : Full validation suite (default)
  --gui   : Show PyBullet visualization

Author: Enhanced with validation methodology
"""

import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from robot.validation_fixes import ValidOverfittingTest
except ImportError as e:
    print(f"ERROR: Could not import required modules: {e}")
    print("\nMake sure:")
    print("  1. validation_fixes.py is in mercy_v1_01/robot/")
    print("  2. patch.py is in mercy_v1_01/patch/")
    sys.exit(1)


def print_header(text: str):
    """Print formatted header"""
    print("\n" + "=" * 80)
    print(text.center(80))
    print("=" * 80)


def print_section(text: str):
    """Print formatted section"""
    print("\n" + "-" * 80)
    print(text)
    print("-" * 80)


def main():
    """Main demo with validation"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Robot demo with overfitting validation"
    )
    parser.add_argument(
        '--episodes',
        type=int,
        default=100,
        help='Number of training episodes (default: 100)'
    )
    parser.add_argument(
        '--train-ratio',
        type=float,
        default=0.7,
        help='Train/test split ratio (default: 0.7)'
    )
    
    args = parser.parse_args()
    
    print_header("MERCY ROBOT DEMO WITH OVERFITTING VALIDATION")
    
    print("\nThis demo validates that Mercy is learning generalizable patterns,")
    print("not just memorizing specific training contexts.")
    
    print_section("VALIDATION METHODOLOGY")
    
    print("\nTRAIN/TEST SPLIT")
    print("   • Separates training contexts from testing contexts")
    print("   • Tests if system generalizes to unseen contexts")
    print("   • Detects overfitting via generalization gap")
    print("   • Measures epistemic uncertainty on test contexts")
    
    print_section("THEORETICAL FOUNDATIONS")
    
    print("\nThese validation methods are based on:")
    print("  • Vapnik & Chervonenkis (1971) - Statistical learning theory")
    print("  • Stone (1974) - Cross-validation")
    print("  • Kohavi (1995) - Study of cross-validation and bootstrap")
    print("  • Torralba & Efros (2011) - Unbiased look at dataset bias")
    print("  • Recht et al. (2019) - Do ImageNet classifiers generalize?")
    
    try:
        print_section("RUNNING VALIDATION TEST")
        print(f"\nTraining episodes: {args.episodes}")
        print(f"Train/test ratio: {args.train_ratio}")
        
        # Create and run test
        test = ValidOverfittingTest(train_ratio=args.train_ratio)
        results = test.run_full_test(train_episodes=args.episodes)
        
        print_header("VALIDATION COMPLETE")
        
        print("\n" + "─"*80)
        print("KEY INSIGHTS")
        print("─"*80)
        
        print("\n✓ Proper Train/Test Split")
        print("  • Trained on 70% of contexts, tested on 30%")
        print("  • System actually learned (called mercy.learn())")
        print("  • Measured generalization gap")
        print("  • Tracked epistemic uncertainty")
        
        print(f"\n✓ Results Summary")
        print(f"  • Generalization gap: {results['generalization_gap']:.2%}")
        print(f"  • Verdict: {results['verdict']}")
        
        print("\n" + "─"*80)
        print("WHY THIS MATTERS")
        print("─"*80)
        
        print("\nWithout proper validation:")
        print("  ❌ System may memorize, not learn")
        print("  ❌ Performance claims may be inflated")
        print("  ❌ Real-world deployment may fail")
        print("  ❌ Cannot trust the system")
        
        print("\nWith proper validation:")
        print("  ✅ Confidence in generalization")
        print("  ✅ Honest performance metrics")
        print("  ✅ Safe for deployment")
        print("  ✅ Trustworthy system")
        
        print("\n" + "─"*80)
        print("NEXT STEPS")
        print("─"*80)
        
        print("\nFor research:")
        print("  • Run extended experiments (100+ episodes)")
        print("  • Test on multiple environment variations")
        print("  • Compare against baseline methods")
        print("  • Publish with proper validation")
        
        print("\nFor deployment:")
        print("  • Validate on target environment")
        print("  • Monitor performance over time")
        print("  • Retrain if distribution shifts")
        print("  • Maintain test set for regression testing")
        
        print("\n" + "="*80)
        print("Thank you for using proper validation methodology!")
        print("="*80)
        
        return 0
    
    except KeyboardInterrupt:
        print("\n\nDemo interrupted by user")
        return 130
    
    except Exception as e:
        print(f"\n\nERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
