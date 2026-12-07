import tkinter as tk
from tkinter import messagebox, filedialog
import sounddevice as sd
import soundfile as sf
import numpy as np
import threading, os, json
import sys
RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))


BG_MAIN, BG_TRACK, BG_HEADER, BG_WAVE = "#0d0b14", "#181426", "#130f1f", "#0a0812"
FG_TEXT, VIOLET, VIOLET_GLOW, PINK_REC, MINT = "#ede9fe", "#7c3aed", "#a78bfa", "#ec4899", "#34d399"

def round_rect(cv, x1, y1, x2, y2, r=12, **kw):
    r = max(1, min(r, abs(x2 - x1) / 2, abs(y2 - y1) / 2))
    pts = [x1+r,y1, x1+r,y1, x2-r,y1, x2-r,y1, x2,y1, x2,y1+r, x2,y1+r, x2,y2-r, x2,y2-r, x2,y2, x2-r,y2, x2-r,y2, x1+r,y2, x1+r,y2, x1,y2, x1,y2-r, x1,y2-r, x1,y1+r, x1,y1+r, x1,y1]
    return cv.create_polygon(pts, smooth=True, **kw)

class PillBtn(tk.Canvas):
    def __init__(self, parent, text, bg_col, fg_col, cmd, w=76, h=28, r=12, parent_bg=BG_HEADER):
        super().__init__(parent, width=w, height=h, bg=parent_bg, highlightthickness=0, cursor="hand2")
        self.cmd = cmd
        self.rect = round_rect(self, 1, 1, w-1, h-1, r=r, fill=bg_col, outline="")
        self.lbl = self.create_text(w//2, h//2, text=text, fill=fg_col, font=("Arial", 9, "bold"))
        self.bind("<Button-1>", lambda e: self.cmd())
    def set_style(self, bg_col=None, fg_col=None, text=None):
        if bg_col: self.itemconfig(self.rect, fill=bg_col)
        if fg_col: self.itemconfig(self.lbl, fill=fg_col)
        if text: self.itemconfig(self.lbl, text=text)

class PillEntry(tk.Canvas):
    def __init__(self, parent, text, w=188, h=26, r=11, parent_bg=BG_TRACK):
        super().__init__(parent, width=w, height=h, bg=parent_bg, highlightthickness=0)
        self.bg_pill = round_rect(self, 1, 1, w-1, h-1, r=r, fill="#221c38", outline="#322854", width=1)
        self.entry = tk.Entry(self, bg="#221c38", fg=FG_TEXT, insertbackground=VIOLET_GLOW, font=("Arial", 10, "bold"), bd=0, highlightthickness=0)
        self.entry.insert(0, text)
        self.create_window(10, h//2, window=self.entry, anchor="w", width=w-20)
        self.entry.bind("<FocusIn>", lambda e: self.itemconfig(self.bg_pill, outline=VIOLET_GLOW))
        self.entry.bind("<FocusOut>", lambda e: self.itemconfig(self.bg_pill, outline="#322854"))
    def get(self): return self.entry.get()

class PillSlider(tk.Canvas):
    def __init__(self, parent, w=188, h=20, val=100, max_val=150, parent_bg=BG_TRACK):
        super().__init__(parent, width=w, height=h, bg=parent_bg, highlightthickness=0, cursor="hand2")
        self.w, self.h, self.val, self.max_val = w, h, val, max_val
        self.bind("<Button-1>", self._move)
        self.bind("<B1-Motion>", self._move)
        self.redraw()
    def _move(self, e):
        x = max(8, min(self.w - 8, e.x))
        self.val = int(((x - 8) / (self.w - 16)) * self.max_val)
        self.redraw()
    def get(self): return self.val
    def redraw(self):
        self.delete("all")
        cy = self.h // 2
        round_rect(self, 4, cy-4, self.w-4, cy+4, r=4, fill="#0a0812", outline="#2a2147", width=1)
        kx = 8 + int((self.val / self.max_val) * (self.w - 16))
        if kx > 9: round_rect(self, 4, cy-4, kx, cy+4, r=4, fill=VIOLET, outline="")
        self.create_oval(kx-6, cy-6, kx+6, cy+6, fill=VIOLET_GLOW, outline="white", width=1)
class TrackRow:
    def __init__(self, parent, index, app):
        self.app, self.index, self.audio_data = app, index, None
        self.samplerate, self.is_muted, self.is_solo = 44100, False, False
        self.offset_sec = self.trim_start_sec = self.trim_end_sec = 0.0
        self.drag_mode, self.drag_start_x, self.drag_orig, self.clip_box = None, 0, (0.0, 0.0, 0.0), (0, 0)

        self.outer = tk.Canvas(parent, bg=BG_MAIN, height=96, highlightthickness=0)
        self.outer.pack(fill="x", padx=12, pady=4)
        self.card_bg = round_rect(self.outer, 2, 2, 920, 94, r=18, fill=BG_TRACK, outline="#2d2449", width=1)

        ctrl = tk.Frame(self.outer, bg=BG_TRACK)
        self.outer.create_window(16, 48, window=ctrl, anchor="w")

        self.name_entry = PillEntry(ctrl, f"Track {index}", w=188, h=26, r=11, parent_bg=BG_TRACK)
        self.name_entry.grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 6))

        self.rec_btn = PillBtn(ctrl, "● REC", "#3b152b", "#f472b6", lambda: app.start_rec(self), w=60, h=24, r=11, parent_bg=BG_TRACK)
        self.rec_btn.grid(row=1, column=0, padx=(0, 3))
        self.stop_btn = PillBtn(ctrl, "■", "#261f3d", FG_TEXT, app.stop_all, w=26, h=24, r=11, parent_bg=BG_TRACK)
        self.stop_btn.grid(row=1, column=1, padx=2)
        self.mute_btn = PillBtn(ctrl, "M", "#261f3d", FG_TEXT, self.toggle_mute, w=26, h=24, r=11, parent_bg=BG_TRACK)
        self.mute_btn.grid(row=1, column=2, padx=2)
        self.solo_btn = PillBtn(ctrl, "S", "#261f3d", FG_TEXT, self.toggle_solo, w=26, h=24, r=11, parent_bg=BG_TRACK)
        self.solo_btn.grid(row=1, column=3, padx=2)
        PillBtn(ctrl, "✖", "#261f3d", "#9ca3af", self.clear_audio, w=26, h=24, r=11, parent_bg=BG_TRACK).grid(row=1, column=4, padx=(3, 0))

        self.vol_scale = PillSlider(ctrl, w=188, h=20, val=100, max_val=150, parent_bg=BG_TRACK)
        self.vol_scale.grid(row=2, column=0, columnspan=5, sticky="w", pady=(4, 0))

        self.canvas = tk.Canvas(self.outer, bg=BG_TRACK, height=74, highlightthickness=0)
        self.wave_win = self.outer.create_window(216, 48, window=self.canvas, anchor="w", width=654)
        self.del_row_btn = PillBtn(self.outer, "", "#261f3d", "#f472b6", lambda: app.delete_track(self), w=28, h=26, r=10, parent_bg=BG_TRACK)
        self.del_row_btn.create_line(9, 8, 19, 8, fill="#f472b6", width=2)
        self.del_row_btn.create_line(12, 6, 16, 6, fill="#f472b6", width=2)
        self.del_row_btn.create_polygon(10, 10, 18, 10, 17, 20, 11, 20, fill="", outline="#f472b6", width=1.5)
        self.del_row_btn.create_line(13, 12, 13, 18, fill="#f472b6", width=1)
        self.del_row_btn.create_line(15, 12, 15, 18, fill="#f472b6", width=1)
        self.del_row_win = self.outer.create_window(904, 48, window=self.del_row_btn, anchor="e")
        self.outer.bind("<Configure>", self._on_resize)
        self.outer.bind("<ButtonPress-1>", lambda e: self.app.select_track(self))
        self.canvas.bind("<Motion>", self._on_hover)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag_mode", None))
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Button-4>", lambda e: self.app.zoom_timeline(0.8))
        self.canvas.bind("<Button-5>", lambda e: self.app.zoom_timeline(1.25))
        self.canvas.bind("<MouseWheel>", lambda e: self.app.zoom_timeline(0.8 if e.delta > 0 else 1.25))
        self.draw_empty_grid()
    def _on_resize(self, e):
        w = max(400, e.width)
        self.outer.coords(self.card_bg, *[c for pt in [(2+18,2),(2+18,2),(w-2-18,2),(w-2-18,2),(w-2,2),(w-2,2+18),(w-2,2+18),(w-2,94-18),(w-2,94-18),(w-2,94),(w-2-18,94),(w-2-18,94),(2+18,94),(2+18,94),(2,94),(2,94-18),(2,94-18),(2,2+18),(2,2+18),(2,2)] for c in pt])
        self.outer.itemconfig(self.wave_win, width=max(200, w - 264))
        self.outer.coords(self.del_row_win, w - 12, 48)
        if not self.app.is_recording: self.draw_waveform()

    def _on_hover(self, e):
        if self.audio_data is None: return self.canvas.config(cursor="")
        x1, x2 = self.clip_box
        if abs(e.x - x1) <= 8 or abs(e.x - x2) <= 8: self.canvas.config(cursor="sb_h_double_arrow")
        elif x1 < e.x < x2: self.canvas.config(cursor="fleur")
        else: self.canvas.config(cursor="")

    def set_selected(self, state):
        self.outer.itemconfig(self.card_bg, outline=VIOLET_GLOW if state else "#2d2449", width=2 if state else 1)

    def _on_press(self, e):
        self.app.select_track(self)
        if self.audio_data is None: return
        x1, x2 = self.clip_box
        self.drag_start_x, self.drag_orig = e.x, (self.offset_sec, self.trim_start_sec, self.trim_end_sec)
        if abs(e.x - x1) <= 8: self.drag_mode = "trim_l"
        elif abs(e.x - x2) <= 8: self.drag_mode = "trim_r"
        elif x1 < e.x < x2: self.drag_mode = "move"

    def _on_drag(self, e):
        if not self.drag_mode or self.audio_data is None: return
        usable_w = max(500, self.canvas.winfo_width()) - 12
        tl = self.app.timeline_sec
        dx_sec = ((e.x - self.drag_start_x) / usable_w) * tl
        total_dur = len(self.audio_data) / self.samplerate
        o_off, o_ts, o_te = self.drag_orig
        if self.drag_mode == "move":
            self.offset_sec = max(0.0, o_off + dx_sec)
        elif self.drag_mode == "trim_l":
            new_ts = max(0.0, min(total_dur - o_te - 0.1, o_ts + dx_sec))
            if o_off + (new_ts - o_ts) >= 0.0:
                self.trim_start_sec, self.offset_sec = new_ts, o_off + (new_ts - o_ts)
        elif self.drag_mode == "trim_r":
            self.trim_end_sec = max(0.0, min(total_dur - o_ts - 0.1, o_te - dx_sec))
        self.draw_waveform()

    def get_rendered_audio(self):
        if self.audio_data is None: return None
        s_idx, e_idx = int(self.trim_start_sec * self.samplerate), len(self.audio_data) - int(self.trim_end_sec * self.samplerate)
        if e_idx <= s_idx: return None
        trimmed = self.audio_data[s_idx:e_idx] * (self.vol_scale.get() / 100.0)
        pad_before = int(self.offset_sec * self.samplerate)
        return np.pad(trimmed, ((pad_before, 0), (0, 0))) if pad_before > 0 else trimmed

    def _draw_grid_bg(self, w):
        round_rect(self.canvas, 2, 2, w-2, 72, r=15, fill=BG_WAVE, outline="#241c3d", width=1)
        usable_w = w - 12
        tl = self.app.timeline_sec
        step_sec = 0.5 if tl <= 4 else (1.0 if tl <= 10 else (2.0 if tl <= 30 else 5.0))
        sec = step_sec
        while sec < tl:
            gx = 6 + int((sec / tl) * usable_w)
            is_major = abs((sec / step_sec) % 4) < 0.01
            self.canvas.create_line(gx, 6, gx, 68, fill="#281f45" if is_major else "#171229")
            if is_major:
                self.canvas.create_text(gx + 3, 62, text=f"{sec:g}s", anchor="w", fill="#4c4170", font=("Arial", 7))
            sec += step_sec

    def draw_empty_grid(self):
        self.canvas.delete("all")
        self._draw_grid_bg(max(500, self.canvas.winfo_width()))
        pass

    def draw_live_recording(self, peaks, elapsed_sec):
        self.canvas.delete("all")
        w = max(500, self.canvas.winfo_width())
        round_rect(self.canvas, 2, 2, w-2, 72, r=15, fill="#241122", outline=PINK_REC, width=2)
        usable_w = w - 12
        tl = self.app.timeline_sec
        cur_x = 6 + min(usable_w, int((elapsed_sec / tl) * usable_w))
        step = max(1, len(peaks) // max(1, cur_x - 6))
        sampled = [max(peaks[i:i+step]) for i in range(0, len(peaks), step)]
        for idx, peak in enumerate(sampled[:max(0, cur_x - 6)]):
            bar_h = min(28, max(2, int(peak * 130)))
            self.canvas.create_line(idx + 6, 37 - bar_h, idx + 6, 37 + bar_h, fill="#f472b6", width=2)
        self.canvas.create_line(cur_x, 4, cur_x, 70, fill="#ffffff", width=2)
        self.canvas.create_polygon(cur_x-5, 4, cur_x+5, 4, cur_x, 11, fill=PINK_REC)
        self.canvas.create_text(14, 15, text=f"● ЗАПИСЬ... {elapsed_sec:.1f} сек", anchor="w", fill="#fbcfe8", font=("Arial", 9, "bold"))

    def draw_waveform(self):
        self.canvas.delete("all")
        if self.audio_data is None or len(self.audio_data) == 0: return self.draw_empty_grid()
        w = max(500, self.canvas.winfo_width())
        self._draw_grid_bg(w)
        usable_w = w - 12
        tl = self.app.timeline_sec
        total_dur = len(self.audio_data) / self.samplerate
        vis_dur = max(0.05, total_dur - self.trim_start_sec - self.trim_end_sec)
        x1 = 6 + int((self.offset_sec / tl) * usable_w)
        clip_w = max(14, int((vis_dur / tl) * usable_w))
        x2 = min(w - 6, x1 + clip_w)
        self.clip_box = (x1, x2)
        if x1 >= w - 6: return
        round_rect(self.canvas, x1, 4, x2, 70, r=12, fill="#1f163b", outline=VIOLET_GLOW, width=2)
        self.canvas.create_line(x1+4, 26, x1+4, 48, fill=MINT, width=2)
        self.canvas.create_line(x2-4, 26, x2-4, 48, fill=MINT, width=2)
        s_idx = int(self.trim_start_sec * self.samplerate)
        e_idx = max(s_idx + 1, len(self.audio_data) - int(self.trim_end_sec * self.samplerate))
        samples = self.audio_data[s_idx:e_idx].flatten()
        full_px_w = max(1, int((vis_dur / tl) * usable_w) - 12)
        vis_px_w = max(1, (x2 - x1) - 12)
        step = max(1, len(samples) // full_px_w)
        peaks = [np.max(np.abs(samples[i:i+step])) for i in range(0, len(samples), step)]
        for idx, peak in enumerate(peaks[:vis_px_w]):
            bar_h = min(25, max(1, int(peak * 110)))
            self.canvas.create_line(x1 + 6 + idx, 37 - bar_h, x1 + 6 + idx, 37 + bar_h, fill="#c4b5fd")
        pass

    def _on_right_click(self, e):
        if self.audio_data is None: return
        if getattr(self.app, "ctx_win", None) and self.app.ctx_win.winfo_exists():
            self.app.ctx_win.destroy()
        items = [
            ("Разделить дорожку здесь", lambda x=e.x: self.split_at_cursor(x), FG_TEXT),
            ("Выровнять громкость", self.normalize_audio, FG_TEXT),
            ("Сгладить начало и конец", self.apply_fades, FG_TEXT),
            ("Перевернуть звук", self.reverse_audio, FG_TEXT),
            ("Повторить дважды", self.loop_clip_x2, VIOLET_GLOW),
            ("Скопировать на новую дорожку", self.duplicate_to_track, VIOLET_GLOW),
            ("Вернуть исходную запись", self.reset_edits, "#a78bfa"),
            ("Очистить дорожку", self.clear_audio, "#f472b6"),
        ]
        w, row_h, pad = 250, 32, 8
        h = len(items) * row_h + pad * 2
        pop = tk.Toplevel(self.root if hasattr(self, "root") else self.app.root)
        self.app.ctx_win = pop
        pop.overrideredirect(True)
        pop.geometry(f"{w}x{h}+{e.x_root}+{e.y_root}")
        pop.configure(bg="#181426")
        cv = tk.Canvas(pop, width=w, height=h, bg="#181426", highlightthickness=1, highlightbackground=VIOLET)
        cv.pack(fill="both", expand=True)
        for idx, (label, cmd, col) in enumerate(items):
            y1 = pad + idx * row_h
            y2 = y1 + row_h - 2
            bg_id = round_rect(cv, 6, y1, w - 6, y2, r=10, fill="#181426", outline="")
            txt_id = cv.create_text(w // 2, (y1 + y2) // 2, text=label, fill=col, font=("DejaVu Sans", 9, "bold"), anchor="center")
            def on_enter(ev, b=bg_id, t=txt_id):
                cv.itemconfig(b, fill=VIOLET)
                cv.itemconfig(t, fill="white")
            def on_leave(ev, b=bg_id, t=txt_id, c=col):
                cv.itemconfig(b, fill="#181426")
                cv.itemconfig(t, fill=c)
            def on_click(ev, fn=cmd):
                pop.destroy()
                fn()
            for tag in (bg_id, txt_id):
                cv.tag_bind(tag, "<Enter>", on_enter)
                cv.tag_bind(tag, "<Leave>", on_leave)
                cv.tag_bind(tag, "<Button-1>", on_click)
        self.app.root.bind("<Button-1>", lambda ev: pop.destroy() if pop.winfo_exists() else None, add="+")

    def _get_trimmed_slice(self):
        s = int(self.trim_start_sec * self.samplerate)
        e = len(self.audio_data) - int(self.trim_end_sec * self.samplerate)
        return self.audio_data[s:e].copy() if e > s else None

    def split_at_cursor(self, click_x):
        usable_w = max(500, self.canvas.winfo_width()) - 12
        click_sec = ((click_x - 6) / usable_w) * self.app.timeline_sec
        total_dur = len(self.audio_data) / self.samplerate
        vis_dur = total_dur - self.trim_start_sec - self.trim_end_sec
        rel_sec = click_sec - self.offset_sec
        if not (0.1 < rel_sec < vis_dur - 0.1):
            return messagebox.showinfo("Разрез", "Кликните правой кнопкой ближе к середине клипа.")
        seg = self._get_trimmed_slice()
        split_idx = int(rel_sec * self.samplerate)
        left_part, right_part = seg[:split_idx], seg[split_idx:]
        self.audio_data = left_part
        self.trim_start_sec = self.trim_end_sec = 0.0
        self.draw_waveform()
        self.app.add_track()
        nt = self.app.tracks[-1]
        nt.audio_data, nt.samplerate = right_part, self.samplerate
        nt.offset_sec = self.offset_sec + rel_sec
        nt.name_entry.entry.delete(0, "end")
        nt.name_entry.entry.insert(0, f"{self.name_entry.get()} (часть 2)")
        nt.draw_waveform()

    def normalize_audio(self):
        mx = float(np.max(np.abs(self.audio_data)))
        if mx > 0:
            self.audio_data = (self.audio_data / mx) * 0.92
            self.draw_waveform()

    def apply_fades(self):
        seg = self._get_trimmed_slice()
        if seg is None: return
        fade_len = min(len(seg) // 3, int(0.15 * self.samplerate))
        if fade_len > 1:
            seg[:fade_len] *= np.linspace(0.0, 1.0, fade_len)[:, None]
            seg[-fade_len:] *= np.linspace(1.0, 0.0, fade_len)[:, None]
        self.audio_data = seg
        self.trim_start_sec = self.trim_end_sec = 0.0
        self.draw_waveform()

    def reverse_audio(self):
        seg = self._get_trimmed_slice()
        if seg is None: return
        self.audio_data = seg[::-1]
        self.trim_start_sec = self.trim_end_sec = 0.0
        self.draw_waveform()

    def loop_clip_x2(self):
        seg = self._get_trimmed_slice()
        if seg is None: return
        self.audio_data = np.concatenate([seg, seg], axis=0)
        self.trim_start_sec = self.trim_end_sec = 0.0
        self.draw_waveform()

    def duplicate_to_track(self):
        seg = self._get_trimmed_slice()
        if seg is None: return
        self.app.add_track()
        nt = self.app.tracks[-1]
        nt.audio_data, nt.samplerate, nt.offset_sec = seg, self.samplerate, self.offset_sec
        nt.name_entry.entry.delete(0, "end")
        nt.name_entry.entry.insert(0, f"{self.name_entry.get()} (копия)")
        nt.draw_waveform()

    def reset_edits(self):
        self.offset_sec = self.trim_start_sec = self.trim_end_sec = 0.0
        self.draw_waveform()

    def toggle_mute(self):
        self.is_muted = not self.is_muted
        self.mute_btn.set_style("#f59e0b" if self.is_muted else "#261f3d", "#0d0b14" if self.is_muted else FG_TEXT)

    def toggle_solo(self):
        self.is_solo = not self.is_solo
        self.solo_btn.set_style(MINT if self.is_solo else "#261f3d", "#0d0b14" if self.is_solo else FG_TEXT)

    def clear_audio(self):
        self.audio_data = None
        self.offset_sec = self.trim_start_sec = self.trim_end_sec = 0.0
        self.draw_empty_grid()
class FLStyleDAW:
    def __init__(self, root):
        self.root = root
        self.root.title("Violet Guitar Studio")
        if os.path.exists(os.path.join(RES_DIR, "icon.png")): self.root.iconphoto(True, tk.PhotoImage(file=os.path.join(RES_DIR, "icon.png")))
        self.root.geometry("1120x600")
        self.root.configure(bg=BG_MAIN)
        self.tracks, self.is_recording, self.is_playing, self.rec_buffer, self.live_peaks = [], False, False, [], []
        self.input_devices, self.active_sr, self.timeline_sec = {}, 44100, 15.0

        top = tk.Frame(root, bg=BG_HEADER, pady=12, padx=16)
        top.pack(fill="x")
        PillBtn(top, "▶ PLAY", VIOLET, "white", self.play_mix, w=82, h=30, r=14).pack(side="left", padx=(0, 8))
        PillBtn(top, "■ STOP", "#2a2244", FG_TEXT, self.stop_all, w=82, h=30, r=14).pack(side="left", padx=(0, 12))
        PillBtn(top, "+ Дорожка", "#221c38", VIOLET_GLOW, self.add_track, w=96, h=30, r=14).pack(side="left", padx=(0, 14))

        tk.Label(top, text="Вход:", bg=BG_HEADER, fg="#a78bfa", font=("Arial", 9, "bold")).pack(side="left")
        self.dev_var = tk.StringVar()
        self.dev_menu = tk.Menu(root, tearoff=0, bg="#221c38", fg=FG_TEXT, activebackground=VIOLET, activeforeground="white", font=("Arial", 9))
        self.dev_btn = PillBtn(top, "Выбор входа ▾", "#221c38", FG_TEXT, self.open_dev_menu, w=175, h=28, r=12)
        self.dev_btn.pack(side="left", padx=6)
        PillBtn(top, "↻", "#221c38", FG_TEXT, self.refresh_devices, w=30, h=28, r=12).pack(side="left", padx=(0, 10))
        
        tk.Label(top, text="Вывод:", bg=BG_HEADER, fg="#a78bfa", font=("Arial", 9, "bold")).pack(side="left")
        self.out_var = tk.StringVar()
        self.output_devices = {}
        self.out_menu = tk.Menu(root, tearoff=0, bg="#221c38", fg=FG_TEXT, activebackground=VIOLET, activeforeground="white", font=("Arial", 9))
        self.out_btn = PillBtn(top, "Вывод ▾", "#221c38", FG_TEXT, self.open_out_menu, w=175, h=28, r=12)
        self.out_btn.pack(side="left", padx=6)

        self.vu_canvas = tk.Canvas(top, width=70, height=16, bg=BG_HEADER, highlightthickness=0)
        self.vu_canvas.pack(side="left", padx=6)
        round_rect(self.vu_canvas, 1, 1, 69, 15, r=7, fill="#0a0812", outline="#2d2449", width=1)
        self.vu_bar = self.vu_canvas.create_rectangle(3, 3, 3, 13, fill=VIOLET_GLOW, width=0)
        self.refresh_devices()

        PillBtn(top, "💾 WAV", "#4c1d95", "white", self.export_mix, w=82, h=30, r=14).pack(side="right")
        self.status_var = tk.StringVar(value="Сетка: 15.0с")
        tk.Label(top, textvariable=self.status_var, bg=BG_HEADER, fg=VIOLET_GLOW, font=("Consolas", 10)).pack(side="right", padx=12)

        cont = tk.Frame(root, bg=BG_MAIN)
        cont.pack(fill="both", expand=True, pady=6)
        self.cv = tk.Canvas(cont, bg=BG_MAIN, highlightthickness=0)
        sb = tk.Scrollbar(cont, orient="vertical", command=self.cv.yview)
        self.tf = tk.Frame(self.cv, bg=BG_MAIN)
        self.tf.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        cw = self.cv.create_window((0, 0), window=self.tf, anchor="nw")
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfig(cw, width=e.width))
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.selected_track = None
        self.clipboard = None
        root.bind_all("<Control-KeyPress>", self._on_hotkey)
        for _ in range(4): self.add_track()
        if self.tracks: self.select_track(self.tracks[0])

    def select_track(self, tr):
        self.selected_track = tr
        for t in self.tracks:
            t.set_selected(t == tr)

    def _on_hotkey(self, e):
        if isinstance(self.root.focus_get(), tk.Entry): return
        if e.keycode == 54 or e.keysym.lower() in ("c", "cyrillic_es"):
            self.copy_selected()
        elif e.keycode == 55 or e.keysym.lower() in ("v", "cyrillic_em"):
            self.paste_to_selected()

    def copy_selected(self):
        tr = self.selected_track
        if not tr or tr.audio_data is None:
            self.status_var.set("Нет звука для копирования")
            return
        seg = tr._get_trimmed_slice()
        if seg is None: return
        self.clipboard = {
            "audio": seg.copy(),
            "sr": tr.samplerate,
            "offset": tr.offset_sec,
            "vol": tr.vol_scale.get(),
            "name": tr.name_entry.get()
        }
        self.status_var.set(f"📋 Скопировано: {tr.name_entry.get()}")

    def delete_track(self, tr):
        if len(self.tracks) <= 1:
            return messagebox.showinfo("Нельзя удалить", "Должна остаться хотя бы одна дорожка.")
        self.tracks.remove(tr)
        tr.outer.destroy()
        for idx, t in enumerate(self.tracks, start=1):
            old_t = t.name_entry.get()
            t.index = idx
            if old_t.startswith("Track "):
                t.name_entry.entry.delete(0, "end")
                t.name_entry.entry.insert(0, f"Track {idx}")
        if self.selected_track == tr:
            self.select_track(self.tracks[-1])
        self.status_var.set("Дорожка удалена")

    def paste_to_selected(self):
        tr = self.selected_track
        if not tr or not self.clipboard:
            self.status_var.set("Буфер пуст")
            return
        clip_audio = self.clipboard["audio"].copy()
        if tr.audio_data is None:
            tr.audio_data = clip_audio
            tr.samplerate = self.clipboard["sr"]
            tr.offset_sec = self.clipboard["offset"]
            tr.trim_start_sec = tr.trim_end_sec = 0.0
            tr.vol_scale.val = self.clipboard["vol"]
            tr.vol_scale.redraw()
            clean_name = self.clipboard["name"].replace(" (копия)", "")
            tr.name_entry.entry.delete(0, "end")
            tr.name_entry.entry.insert(0, f"{clean_name} (копия)")
        else:
            existing = tr._get_trimmed_slice()
            tr.audio_data = np.concatenate([existing, clip_audio], axis=0)
            tr.trim_start_sec = tr.trim_end_sec = 0.0
        total_dur = len(tr.audio_data) / tr.samplerate
        if tr.offset_sec + total_dur > self.timeline_sec * 0.92:
            self.timeline_sec = round((tr.offset_sec + total_dur) * 1.25, 1)
            for t in self.tracks: t.draw_waveform()
        else:
            tr.draw_waveform()
        self.status_var.set(f"📥 Вставлено ({total_dur:.1f}с)")

    def zoom_timeline(self, factor):
        self.timeline_sec = max(2.0, min(180.0, round(self.timeline_sec * factor, 1)))
        self.status_var.set(f"Сетка: {self.timeline_sec:.1f}с")
        for t in self.tracks:
            if not self.is_recording: t.draw_waveform()

    def _load_prefs(self):
        try:
            with open(os.path.join(APP_DIR, "settings.json"), "r", encoding="utf-8") as f: return json.load(f)
        except Exception:
            return {}

    def _save_prefs(self, key, val):
        data = self._load_prefs()
        data[key] = val
        with open(os.path.join(APP_DIR, "settings.json"), "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)

    def open_dev_menu(self):
        self.dev_menu.tk_popup(self.dev_btn.winfo_rootx(), self.dev_btn.winfo_rooty() + self.dev_btn.winfo_height())

    def open_out_menu(self):
        self.out_menu.tk_popup(self.out_btn.winfo_rootx(), self.out_btn.winfo_rooty() + self.out_btn.winfo_height())

    def select_device(self, label, save=True):
        self.dev_var.set(label)
        raw_name = label.split(": ", 1)[1] if ": " in label else label
        if save:
            self._save_prefs("in_dev", raw_name)
            self.refresh_devices()
            return
        is_def = (self._load_prefs().get("in_dev") == raw_name)
        prefix = "★ " if is_def else ""
        short = raw_name if len(raw_name) <= 17 else raw_name[:16] + "…"
        self.dev_btn.set_style(text=f"{prefix}{short} ▾")

    def select_out_device(self, label, save=True):
        self.out_var.set(label)
        raw_name = label.split(": ", 1)[1] if ": " in label else label
        if save:
            self._save_prefs("out_dev", raw_name)
            self.refresh_devices()
            return
        is_def = (self._load_prefs().get("out_dev") == raw_name)
        prefix = "★ " if is_def else ""
        short = raw_name if len(raw_name) <= 16 else raw_name[:15] + "…"
        self.out_btn.set_style(text=f"{prefix}{short} ▾")

    def refresh_devices(self):
        prefs = self._load_prefs()
        saved_in, saved_out = prefs.get("in_dev"), prefs.get("out_dev")
        self.input_devices.clear()
        self.output_devices.clear()
        self.dev_menu.delete(0, "end")
        self.out_menu.delete(0, "end")
        in_names, out_names, def_in, def_out = [], [], None, None
        for idx, dev in enumerate(sd.query_devices()):
            dname = dev['name'][:24]
            if dev['max_input_channels'] > 0:
                label = f"{idx}: {dname}"
                self.input_devices[label] = idx
                in_names.append(label)
                mark = "★ " if saved_in == dname else "   "
                self.dev_menu.add_command(label=f"{mark}{label} (по умолч.)" if saved_in == dname else f"{mark}{label}", command=lambda l=label: self.select_device(l, True))
                if saved_in == dname: def_in = label
                elif def_in is None and ("pipewire" in dname.lower() or "default" in dname.lower()): def_in = label
            if dev['max_output_channels'] > 0:
                label = f"{idx}: {dname}"
                self.output_devices[label] = idx
                out_names.append(label)
                mark = "★ " if saved_out == dname else "   "
                self.out_menu.add_command(label=f"{mark}{label} (по умолч.)" if saved_out == dname else f"{mark}{label}", command=lambda l=label: self.select_out_device(l, True))
                if saved_out == dname: def_out = label
                elif def_out is None and ("pipewire" in dname.lower() or "default" in dname.lower()): def_out = label
        if in_names: self.select_device(def_in if def_in else in_names[0], False)
        if out_names: self.select_out_device(def_out if def_out else out_names[0], False)

    def add_track(self):
        tr = TrackRow(self.tf, len(self.tracks) + 1, self)
        self.tracks.append(tr)
        self.root.update_idletasks()
        w = self.cv.winfo_width()
        if w > 100:
            class Ev: pass
            ev = Ev(); ev.width = w - 24
            tr._on_resize(ev)

    def get_mixed_audio(self, exclude=None):
        solo = any(t.is_solo for t in self.tracks if t != exclude)
        arrs = []
        for t in self.tracks:
            if t == exclude or t.audio_data is None: continue
            if (solo and not t.is_solo) or (not solo and t.is_muted): continue
            r = t.get_rendered_audio()
            if r is not None: arrs.append(r)
        if not arrs: return None
        ml = max(len(a) for a in arrs)
        mix = sum(np.pad(a, ((0, ml - len(a)), (0, 0))) for a in arrs)
        mv = np.max(np.abs(mix))
        return mix / mv if mv > 1.0 else mix

    def update_vu(self, level):
        w = max(3, min(81, 3 + int(level * 450)))
        self.vu_canvas.coords(self.vu_bar, 3, 3, w, 13)
        self.vu_canvas.itemconfig(self.vu_bar, fill=PINK_REC if level > 0.7 else (VIOLET_GLOW if level > 0.3 else MINT))
    def start_rec(self, tr):
        if self.is_recording or self.is_playing: return
        dev_id = self.input_devices.get(self.dev_var.get())
        dev_info = sd.query_devices(dev_id)
        sr, ch = int(dev_info['default_samplerate']), min(2, int(dev_info['max_input_channels']))
        self.active_sr = tr.samplerate = sr
        tr.offset_sec = tr.trim_start_sec = tr.trim_end_sec = 0.0
        self.is_recording, self.rec_buffer, self.live_peaks = True, [], []
        tr.rec_btn.set_style(PINK_REC, "white", "● REC...")
        self.status_var.set(f"● ЗАПИСЬ ({sr}Hz)")
        def run():
            try:
                bm = self.get_mixed_audio(exclude=tr)
                out_id = self.output_devices.get(self.out_var.get())
                if bm is not None: sd.play(bm, sr, device=out_id)
                def cb(indata, frames, t, s):
                    if self.is_recording:
                        mono = np.mean(indata, axis=1, keepdims=True)
                        self.rec_buffer.append(mono.copy())
                        lvl = float(np.max(np.abs(mono)))
                        self.live_peaks.append(lvl)
                        self.root.after(0, lambda: self.update_vu(lvl))
                with sd.InputStream(device=dev_id, samplerate=sr, channels=ch, callback=cb):
                    while self.is_recording:
                        sec = sum(len(b) for b in self.rec_buffer) / sr
                        if sec > self.timeline_sec * 0.9:
                            self.timeline_sec = round(sec * 1.3, 1)
                        peaks_snap = list(self.live_peaks)
                        self.root.after(0, lambda p=peaks_snap, s=sec: tr.draw_live_recording(p, s))
                        sd.sleep(60)
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("Ошибка звука", f"{e}"))
            finally:
                sd.stop()
                self.is_recording = False
                self.root.after(0, lambda: self.update_vu(0))
                self.root.after(0, lambda: tr.rec_btn.set_style("#3b152b", "#f472b6", "● REC"))
            if self.rec_buffer:
                tr.audio_data = np.concatenate(self.rec_buffer, axis=0)
                self.root.after(0, tr.draw_waveform)
                self.status_var.set(f"Сетка: {self.timeline_sec:.1f}с")
        threading.Thread(target=run, daemon=True).start()

    def play_mix(self):
        if self.is_recording or self.is_playing: return
        mix = self.get_mixed_audio()
        if mix is None: return messagebox.showwarning("Пусто", "Запишите дорожку!")
        self.is_playing = True
        self.status_var.set("▶ Воспроизведение")
        def run():
            sd.play(mix, self.active_sr, device=self.output_devices.get(self.out_var.get()))
            sd.wait()
            self.is_playing = False
            self.status_var.set(f"Сетка: {self.timeline_sec:.1f}с")
        threading.Thread(target=run, daemon=True).start()

    def stop_all(self):
        self.is_recording = self.is_playing = False
        sd.stop()
        self.status_var.set(f"Сетка: {self.timeline_sec:.1f}с")

    def export_mix(self):
        mix = self.get_mixed_audio()
        if mix is None: return messagebox.showwarning("Пусто", "Нечего сохранять!")
        win = tk.Toplevel(self.root)
        win.title("Экспорт трека")
        win.geometry("460x250")
        win.configure(bg=BG_MAIN)
        win.resizable(False, False)
        default_dir = os.path.expanduser("~/Music") if os.path.exists(os.path.expanduser("~/Music")) else os.path.expanduser("~")
        dir_var = tk.StringVar(value=default_dir)
        tk.Label(win, text="Сохранение готового микса", bg=BG_MAIN, fg=VIOLET_GLOW, font=("Arial", 11, "bold")).pack(pady=(14, 8))
        f_name = tk.Frame(win, bg=BG_MAIN); f_name.pack(fill="x", padx=20, pady=4)
        tk.Label(f_name, text="Имя файла:", bg=BG_MAIN, fg=FG_TEXT, font=("Arial", 9)).pack(side="left")
        name_pill = PillEntry(f_name, "my_guitar_track", w=230, h=28, r=12, parent_bg=BG_MAIN); name_pill.pack(side="right")
        f_dir = tk.Frame(win, bg=BG_MAIN); f_dir.pack(fill="x", padx=20, pady=6)
        tk.Label(f_dir, textvariable=dir_var, bg=BG_MAIN, fg="#a78bfa", font=("Arial", 8), width=32, anchor="w").pack(side="left")
        def choose_dir():
            d = filedialog.askdirectory(initialdir=dir_var.get(), parent=win)
            if d: dir_var.set(d)
        PillBtn(f_dir, "📁 Папка...", "#261f3d", FG_TEXT, choose_dir, w=95, h=26, r=11, parent_bg=BG_MAIN).pack(side="right")
        f_fmt = tk.Frame(win, bg=BG_MAIN); f_fmt.pack(fill="x", padx=20, pady=4)
        tk.Label(f_fmt, text="Формат:", bg=BG_MAIN, fg=FG_TEXT, font=("Arial", 9)).pack(side="left")
        fmt_var = tk.StringVar(value="WAV")
        for fmt in ("WAV", "FLAC", "OGG"):
            tk.Radiobutton(f_fmt, text=fmt, variable=fmt_var, value=fmt, bg=BG_MAIN, fg=VIOLET_GLOW, selectcolor="#221c38", activebackground=BG_MAIN, activeforeground="white", font=("Arial", 9, "bold")).pack(side="left", padx=10)
        def do_save():
            fname = name_pill.get().strip() or "my_guitar_track"
            ext = fmt_var.get().lower()
            if not fname.lower().endswith("." + ext): fname += "." + ext
            full_path = os.path.join(dir_var.get(), fname)
            try:
                sf.write(full_path, mix, self.active_sr)
                self.status_var.set(f"💾 {fname}")
                win.destroy()
                messagebox.showinfo("Готово", f"Трек успешно сохранён:\n{full_path}")
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось сохранить:\n{e}", parent=win)
        PillBtn(win, "💾 Сохранить трек", VIOLET, "white", do_save, w=160, h=32, r=14, parent_bg=BG_MAIN).pack(pady=14)

if __name__ == "__main__":
    root = tk.Tk()
    FLStyleDAW(root)
    root.mainloop()
