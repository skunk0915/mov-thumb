import os
import subprocess
import sys
import shutil
import threading
import time

# --- Core Logic ---

def get_video_duration(filepath):
    cmd = [
        'ffprobe', 
        '-v', 'error', 
        '-show_entries', 'format=duration', 
        '-of', 'default=noprint_wrappers=1:nokey=1', 
        filepath
    ]
    try:
        output = subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode().strip()
        return float(output)
    except Exception as e:
        # print(f"Error checking duration for {filepath}: {e}") # Optional debug
        return None

def process_videos_logic(folder, log_func, progress_func, check_stop_func=lambda: False):
    video_extensions = {'.mp4', '.mov', '.avi', '.mkv', '.wmv', '.flv', '.webm', '.m4v'}
    try:
        files = [f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in video_extensions]
    except FileNotFoundError:
        log_func("指定されたフォルダが見つかりません。")
        return

    total_files = len(files)
    if total_files == 0:
        log_func("動画ファイルが見つかりませんでした。")
        return

    log_func(f"{total_files} 個の動画ファイルが見つかりました。処理を開始します...")
    
    success_count = 0
    error_count = 0

    for i, filename in enumerate(files):
        if check_stop_func():
            log_func("処理が中断されました。")
            break

        filepath = os.path.join(folder, filename)
        progress_func(f"処理中 ({i+1}/{total_files}): {filename}", (i / total_files) * 100)
        
        output_filename = os.path.splitext(filename)[0] + ".jpg"
        output_path = os.path.join(folder, output_filename)

        if os.path.exists(output_path):
                log_func(f"[SKIP] 既に存在します: {output_filename}")
                continue

        duration = get_video_duration(filepath)
        if duration is None:
            log_func(f"[ERROR] 再生時間を取得できませんでした: {filename}")
            error_count += 1
            continue

        # Calculate 4 timestamps (20%, 40%, 60%, 80%)
        timestamps = [duration * 0.2, duration * 0.4, duration * 0.6, duration * 0.8]

        # Construct ffmpeg command for 2x2 grid
        # We input the file 4 times at different seek points
        cmd = ['ffmpeg']
        
        # Add inputs
        for ts in timestamps:
            cmd.extend(['-ss', str(ts), '-i', filepath])
        
        # Construct Filter Complex
        # 1. Scale each input to 640px width (maintain aspect ratio)
        # 2. hstack (horizontal stack) for top and bottom rows
        # 3. vstack (vertical stack) to combine rows
        filter_complex = (
            "[0:v]scale=640:-1[v0];[1:v]scale=640:-1[v1];[2:v]scale=640:-1[v2];[3:v]scale=640:-1[v3];"
            "[v0][v1]hstack=inputs=2[top];"
            "[v2][v3]hstack=inputs=2[bot];"
            "[top][bot]vstack=inputs=2[out]"
        )

        cmd.extend([
            '-filter_complex', filter_complex,
            '-map', '[out]',
            '-vframes', '1',
            '-q:v', '2',
            '-y', 
            output_path
        ])

        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
            log_func(f"[OK] 作成完了: {output_filename}")
            success_count += 1
        except subprocess.CalledProcessError as e:
            log_func(f"[ERROR] 変換失敗: {filename}")
            error_count += 1

    progress_func("完了", 100)
    log_func("-" * 30)
    log_func(f"処理完了: 成功 {success_count} / 失敗 {error_count} / スキップ {total_files - success_count - error_count}")


# --- GUI Implementation ---

def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    class ThumbnailApp:
        def __init__(self, root):
            self.root = root
            self.root.title("動画サムネイル一括作成")
            self.root.geometry("600x450")

            self.target_folder = tk.StringVar()
            self.status = tk.StringVar(value="待機中")
            self.progress_var = tk.DoubleVar()
            self.is_running = False
            self.stop_requested = False

            self.create_widgets()

        def create_widgets(self):
            frame_input = tk.Frame(self.root, padx=10, pady=10)
            frame_input.pack(fill=tk.X)

            tk.Label(frame_input, text="動画ファイルがあるフォルダを選択してください:", anchor="w").pack(fill=tk.X)
            frame_folder = tk.Frame(frame_input)
            frame_folder.pack(fill=tk.X, pady=5)

            tk.Entry(frame_folder, textvariable=self.target_folder, width=50).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
            tk.Button(frame_folder, text="参照...", command=self.browse_folder).pack(side=tk.LEFT)

            # Options
            frame_options = tk.LabelFrame(self.root, text="オプション", padx=10, pady=10)
            frame_options.pack(fill=tk.X, padx=10, pady=5)
            tk.Label(frame_options, text="生成位置: 動画の中間地点").pack(anchor="w")
            tk.Label(frame_options, text="出力形式: [元ファイル名].jpg").pack(anchor="w")

            # Actions
            frame_actions = tk.Frame(self.root, padx=10, pady=10)
            frame_actions.pack(fill=tk.X)
            self.btn_run = tk.Button(frame_actions, text="サムネイル作成開始", command=self.start_processing_thread, bg="#007bff", fg="black", height=2)
            self.btn_run.pack(fill=tk.X)

            # Progress
            frame_progress = tk.Frame(self.root, padx=10, pady=10)
            frame_progress.pack(fill=tk.BOTH, expand=True)
            self.lbl_status = tk.Label(frame_progress, textvariable=self.status, anchor="w")
            self.lbl_status.pack(fill=tk.X)
            ttk.Progressbar(frame_progress, variable=self.progress_var, maximum=100).pack(fill=tk.X, pady=5)

            self.text_log = tk.Text(frame_progress, height=10, state="disabled")
            self.scroll_log = tk.Scrollbar(frame_progress, command=self.text_log.yview)
            self.text_log.configure(yscrollcommand=self.scroll_log.set)
            self.text_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            self.scroll_log.pack(side=tk.RIGHT, fill=tk.Y)

        def browse_folder(self):
            folder = filedialog.askdirectory()
            if folder:
                self.target_folder.set(folder)

        def log(self, message):
            self.text_log.configure(state="normal")
            self.text_log.insert(tk.END, message + "\n")
            self.text_log.see(tk.END)
            self.text_log.configure(state="disabled")

        def start_processing_thread(self):
            if self.is_running:
                return
            folder = self.target_folder.get()
            if not folder or not os.path.isdir(folder):
                messagebox.showerror("エラー", "有効なフォルダを選択してください。")
                return

            self.is_running = True
            self.stop_requested = False
            self.btn_run.configure(state="disabled")
            self.text_log.configure(state="normal")
            self.text_log.delete(1.0, tk.END)
            self.text_log.configure(state="disabled")
            
            thread = threading.Thread(target=self.run_process, args=(folder,))
            thread.start()

        def run_process(self, folder):
            def update_status_safe(text, progress):
                self.status.set(text)
                self.progress_var.set(progress)

            process_videos_logic(folder, self.log, update_status_safe, lambda: self.stop_requested)
            
            # Finish on UI thread naturally (or via `after` if strict) - here simple set is okay in tk usually
            self.is_running = False
            self.btn_run.configure(state="normal")
            messagebox.showinfo("完了", "すべての処理が終了しました。")

    root = tk.Tk()
    if shutil.which("ffmpeg") is None:
         messagebox.showwarning("警告", "ffmpegがパスに通っていない可能性があります。")
    app = ThumbnailApp(root)
    root.mainloop()


# --- CLI Implementation ---

def run_cli():
    print("=" * 40)
    print("動画サムネイル一括作成ツール (CLIモード)")
    print("=" * 40)
    
    if shutil.which("ffmpeg") is None:
        print("[エラー] ffmpegが見つかりません。インストールしてください (brew install ffmpeg)。")
        return

    while True:
        folder = input("対象のフォルダパスを入力してください (終了するには q): ").strip()
        if folder.lower() == 'q':
            break
        
        # Remove quotes if user dragged and dropped
        folder = folder.strip('"').strip("'")

        if not os.path.isdir(folder):
            print("有効なディレクトリではありません。もう一度入力してください。")
            continue
            
        print(f"\nフォルダ '{folder}' を処理します...")
        
        def cli_log(msg):
            print(msg)
            
        def cli_progress(text, percent):
            # Simple progress output
            sys.stdout.write(f"\r{text} [{percent:.1f}%]")
            sys.stdout.flush()

        process_videos_logic(folder, cli_log, cli_progress)
        print("\n") # Newline after progress
        break


if __name__ == "__main__":
    # Check for --gui flag
    use_gui = "--gui" in sys.argv

    if use_gui:
        try:
            import tkinter
            run_gui()
        except ImportError:
            print("[エラー] tkinterが見つかりません。CLIモードで実行します。")
            run_cli()
        except Exception as e:
            print(f"[エラー] GUIの起動に失敗しました: {e}")
            print("CLIモードで実行します。")
            run_cli()
    else:
        # Default to CLI to avoid crashes on some macOS environments
        run_cli()

