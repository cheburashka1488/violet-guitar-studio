cd ~/my_daw && python3 -c '
code = open("recorder.py", "r", encoding="utf-8").read()

# 1. Фильтрация WDM-KS, подпись драйвера и выбор системного микшера Windows по умолчанию
old_ref = """    def refresh_devices(self):
        prefs = self._load_prefs()
        saved_in, saved_out = prefs.get("in_dev"), prefs.get("out_dev")
        self.input_devices.clear()
        self.output_devices.clear()
        self.dev_menu.delete(0, "end")
        self.out_menu.delete(0, "end")
        in_names, out_names, def_in, def_out = [], [], None, None
        for idx, dev in enumerate(sd.query_devices()):
            dname = dev[\x27name\x27][:24]
            if dev[\x27max_input_channels\x27] > 0:
                label = f"{idx}: {dname}"
                self.input_devices[label] = idx
                in_names.append(label)
                mark = "★ " if saved_in == dname else "   "
                self.dev_menu.add_command(label=f"{mark}{label} (по умолч.)" if saved_in == dname else f"{mark}{label}", command=lambda l=label: self.select_device(l, True))
                if saved_in == dname: def_in = label
                elif def_in is None and ("pipewire" in dname.lower() or "default" in dname.lower()): def_in = label
            if dev[\x27max_output_channels\x27] > 0:
                label = f"{idx}: {dname}"
                self.output_devices[label] = idx
                out_names.append(label)
                mark = "★ " if saved_out == dname else "   "
                self.out_menu.add_command(label=f"{mark}{label} (по умолч.)" if saved_out == dname else f"{mark}{label}", command=lambda l=label: self.select_out_device(l, True))
                if saved_out == dname: def_out = label
                elif def_out is None and ("pipewire" in dname.lower() or "default" in dname.lower()): def_out = label
        if in_names: self.select_device(def_in if def_in else in_names[0], False)
        if out_names: self.select_out_device(def_out if def_out else out_names[0], False)"""

new_ref = """    def refresh_devices(self):
        prefs = self._load_prefs()
        saved_in, saved_out = prefs.get("in_dev"), prefs.get("out_dev")
        self.input_devices.clear()
        self.output_devices.clear()
        self.dev_menu.delete(0, "end")
        self.out_menu.delete(0, "end")
        in_names, out_names, def_in, def_out = [], [], None, None
        hostapis = sd.query_hostapis()
        for idx, dev in enumerate(sd.query_devices()):
            api = hostapis[dev[\x27hostapi\x27]][\x27name\x27]
            if "WDM-KS" in api: continue
            tag = "DS" if "DirectSound" in api else ("WASAPI" if "WASAPI" in api else ("MME" if "MME" in api else api[:6]))
            dname = f"{dev[\x27name\x27][:20]} [{tag}]"
            if dev[\x27max_input_channels\x27] > 0:
                label = f"{idx}: {dname}"
                self.input_devices[label] = idx
                in_names.append(label)
                mark = "★ " if saved_in == dname else "   "
                self.dev_menu.add_command(label=f"{mark}{label} (по умолч.)" if saved_in == dname else f"{mark}{label}", command=lambda l=label: self.select_device(l, True))
                if saved_in == dname: def_in = label
                elif def_in is None and any(k in dname.lower() for k in ("pipewire", "default", "mapper", "первичный", "primary")): def_in = label
            if dev[\x27max_output_channels\x27] > 0:
                label = f"{idx}: {dname}"
                self.output_devices[label] = idx
                out_names.append(label)
                mark = "★ " if saved_out == dname else "   "
                self.out_menu.add_command(label=f"{mark}{label} (по умолч.)" if saved_out == dname else f"{mark}{label}", command=lambda l=label: self.select_out_device(l, True))
                if saved_out == dname: def_out = label
                elif def_out is None and any(k in dname.lower() for k in ("pipewire", "default", "mapper", "первичный", "primary")): def_out = label
        if in_names: self.select_device(def_in if def_in else in_names[0], False)
        if out_names: self.select_out_device(def_out if def_out else out_names[0], False)"""

# 2. Умный подбор параметров потока (если устройство не берёт default_samplerate или 2 канала)
old_stream = """                with sd.InputStream(device=dev_id, samplerate=sr, channels=ch, callback=cb):
                    while self.is_recording:"""

new_stream = """                stream = None
                for try_sr in (sr, 48000, 44100):
                    for try_ch in (1, ch):
                        try:
                            stream = sd.InputStream(device=dev_id, samplerate=try_sr, channels=try_ch, callback=cb)
                            self.active_sr = tr.samplerate = try_sr
                            break
                        except Exception:
                            stream = None
                    if stream: break
                if stream is None:
                    stream = sd.InputStream(device=dev_id, callback=cb)
                with stream:
                    while self.is_recording:"""

assert old_ref in code and old_stream in code, "Блок не найден"
code = code.replace(old_ref, new_ref).replace(old_stream, new_stream)
open("recorder.py", "w", encoding="utf-8").write(code)
print("Готово: исправления для Windows успешно внесены!")
'
