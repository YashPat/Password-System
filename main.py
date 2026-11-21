"""
Main entry point for password generation and recovery system.
Provides interactive CLI for generating passwords and recovering them.
"""
import sys
from password_generator import create_password_with_keys
from password_recovery import compute_from_keys
from utils import key_version, parse_keys, validate_keys
import config


def print_separator():
    """Print a visual separator."""
    print("\n" + "=" * 60 + "\n")


def generation_mode():
    """Handle password generation mode."""
    print_separator()
    print("PASSWORD GENERATION MODE")
    print_separator()
    print("Generating new password and recovery keys...")
    print("(This is instant after a short speed calibration.)")
    print()
    
    # Create password and keys
    password, keys_string = create_password_with_keys()
    
    print_separator()
    print("✓ Password generated successfully!")
    print_separator()
    print("YOUR PASSWORD:")
    print(f"  {password}")
    print()
    print("YOUR RECOVERY KEYS (save these securely!):")
    print(keys_string)
    print_separator()
    print("IMPORTANT: Save the recovery keys above. You will need them")
    print("to recover your password later.")
    print("Recovering it later takes about 12 hours (at least 8 even with optimized code, on this machine).")
    print_separator()


def recovery_mode():
    """Handle password recovery mode."""
    print_separator()
    print("PASSWORD RECOVERY MODE")
    print_separator()
    print("Enter your recovery keys below.")
    print("(This computation will take about 12 hours)")
    print()
    
    # Get keys from user
    print("Paste your recovery keys (JSON format):")
    print("(Press Enter, then paste the keys, then press Enter again)")
    
    keys_lines = []
    try:
        while True:
            line = input()
            if line.strip() == "" and keys_lines:
                break
            keys_lines.append(line)
    except EOFError:
        pass
    
    keys_string = "\n".join(keys_lines).strip()
    
    if not keys_string:
        print("Error: No keys provided.")
        return
    
    # Parse keys
    keys = parse_keys(keys_string)
    if not keys or not validate_keys(keys):
        print("Error: Invalid recovery keys format.")
        print("Paste the whole JSON block you saved when generating.")
        return
    
    # Estimate time (measures this machine for ~2 s)
    if key_version(keys) == 2:
        label, count = "Squarings", keys["squarings"]
        estimated_time = config.estimate_v2_time(count)
    else:
        label, count = "Iterations", keys["iterations"]
        estimated_time = config.estimate_time(count)
    estimated_hours = estimated_time / 3600
    
    print_separator()
    print("Recovery parameters:")
    print(f"  {label}: {count:,}")
    print(f"  Estimated time: {estimated_hours:.1f} hours")
    print()
    print("Starting password recovery computation...")
    print("(You can monitor progress with the progress bar below)")
    print_separator()
    
    # Recover password
    password = compute_from_keys(keys)
    
    if password:
        print_separator()
        print("✓ Password recovered successfully!")
        print_separator()
        print("YOUR PASSWORD:")
        print(f"  {password}")
        print_separator()
    else:
        print_separator()
        print("✗ Error: Failed to recover password.")
        print("Please check that your recovery keys are correct.")
        print_separator()


def plain_main():
    """Plain prompt-based menu (the original CLI)."""
    print("=" * 60)
    print("PASSWORD GENERATION & RECOVERY SYSTEM")
    print("=" * 60)
    print()
    print("Select mode:")
    print("  1. Generate new password (instant)")
    print("  2. Recover password from keys (~12 hours)")
    print("  3. Exit")
    print()
    
    while True:
        try:
            choice = input("Enter choice (1-3): ").strip()
            
            if choice == "1":
                generation_mode()
                break
            elif choice == "2":
                recovery_mode()
                break
            elif choice == "3":
                print("Exiting...")
                sys.exit(0)
            else:
                print("Invalid choice. Please enter 1, 2, or 3.")
        except KeyboardInterrupt:
            print("\n\nExiting...")
            sys.exit(0)
        except Exception as e:
            print(f"Error: {e}")
            sys.exit(1)


def main():
    """Run the TUI, or the plain prompt-based menu with --plain."""
    if "--plain" in sys.argv[1:]:
        plain_main()
    else:
        from tui import run

        run()


if __name__ == "__main__":
    main()
