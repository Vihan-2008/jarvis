"""Native folder selection runs on the main thread of a separate process."""
import json
import sys


def main():
    import tkinter as tk
    from tkinter.filedialog import askdirectory, askopenfilename

    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        if sys.argv[1:2] == ["--file"]:
            folder = askopenfilename(parent=root, title=" ".join(sys.argv[3:]) or "Open a file", filetypes=[("JARVIS", "*" + sys.argv[2]), ("All files", "*")])
        else:
            folder = askdirectory(parent=root, title=" ".join(sys.argv[1:]) or "Open a project folder", mustexist=True)
        print(json.dumps(folder or ""))
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
