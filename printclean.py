import os, sys, threading, io
import numpy as np
from PIL import Image, ImageFilter
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

IMG_EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff', '.webp')

def clean(img, mode="bw", strength=50):
    """Flatten uneven lighting/shadows, then output crisp B/W or clean grayscale."""
    g = img.convert("L")
    w, h = g.size
    f = 8
    small = g.resize((max(1, w // f), max(1, h // f)), Image.BILINEAR)
    k = 9 if min(small.size) > 20 else 3
    small = small.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.GaussianBlur(4))
    bg = np.asarray(small.resize((w, h), Image.BILINEAR), dtype=np.float32)
    a = np.asarray(g, dtype=np.float32)
    norm = np.clip(a / np.maximum(bg, 1.0), 0, 1.2)
    norm = np.clip(norm, 0, 1)
    # strength 0..100 -> threshold 0.60..0.90
    thr = 0.60 + 0.30 * (strength / 100.0)
    if mode == "bw":
        out = np.where(norm < thr, 0, 255).astype(np.uint8)
        return Image.fromarray(out).convert("1", dither=Image.NONE)
    # clean grayscale: white background, stretched darks
    lo = 0.25
    out = np.clip((norm - lo) / (thr + 0.05 - lo), 0, 1)
    out = (out ** 1.3 * 255).astype(np.uint8)
    return Image.fromarray(out)

def process_file(path, mode, strength, dpi, outdir):
    base = os.path.splitext(os.path.basename(path))[0]
    ext = os.path.splitext(path)[1].lower()
    pages = []
    if ext == ".pdf":
        import fitz
        doc = fitz.open(path)
        for p in doc:
            pix = p.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
            im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            pages.append(clean(im, mode, strength))
        doc.close()
    else:
        im = Image.open(path)
        im.load()
        pages.append(clean(im, mode, strength))
    out = os.path.join(outdir or os.path.dirname(path), base + "_print.pdf")
    first, rest = pages[0], pages[1:]
    first.save(out, "PDF", resolution=dpi, save_all=True, append_images=rest)
    return out

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PrintClean - Clear B/W for printing")
        self.geometry("620x440")
        self.files = []
        self.mode = tk.StringVar(value="bw")
        self.dpi = tk.IntVar(value=300)
        self.strength = tk.IntVar(value=50)
        top = tk.Frame(self); top.pack(fill="x", padx=10, pady=8)
        tk.Button(top, text="Add images / PDFs...", command=self.add, width=22).pack(side="left")
        tk.Button(top, text="Clear list", command=self.clear).pack(side="left", padx=6)
        self.lb = tk.Listbox(self, height=9); self.lb.pack(fill="both", expand=True, padx=10)
        opt = tk.LabelFrame(self, text="Options"); opt.pack(fill="x", padx=10, pady=8)
        tk.Radiobutton(opt, text="Pure Black & White", variable=self.mode, value="bw").grid(row=0, column=0, sticky="w")
        tk.Radiobutton(opt, text="Clean Grayscale", variable=self.mode, value="gray").grid(row=0, column=1, sticky="w")
        tk.Label(opt, text="DPI:").grid(row=0, column=2, padx=(20, 2))
        ttk.Combobox(opt, textvariable=self.dpi, values=[200, 300, 400, 600], width=6, state="readonly").grid(row=0, column=3)
        tk.Label(opt, text="Darkness:").grid(row=1, column=0, sticky="w")
        tk.Scale(opt, from_=0, to=100, orient="horizontal", variable=self.strength, length=300).grid(row=1, column=1, columnspan=3, sticky="w")
        self.pb = ttk.Progressbar(self); self.pb.pack(fill="x", padx=10)
        self.status = tk.Label(self, text="Output: <name>_print.pdf next to the original file", anchor="w")
        self.status.pack(fill="x", padx=10)
        self.btn = tk.Button(self, text="START", font=("Tahoma", 11, "bold"), command=self.run, height=2)
        self.btn.pack(fill="x", padx=10, pady=8)

    def add(self):
        fs = filedialog.askopenfilenames(filetypes=[("Images & PDF", "*.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp")])
        for f in fs:
            if f not in self.files:
                self.files.append(f); self.lb.insert("end", f)

    def clear(self):
        self.files = []; self.lb.delete(0, "end")

    def run(self):
        if not self.files:
            messagebox.showinfo("PrintClean", "Add files first."); return
        self.btn.config(state="disabled"); self.pb.config(maximum=len(self.files), value=0)
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        outs, errs = [], []
        for i, f in enumerate(self.files, 1):
            try:
                outs.append(process_file(f, self.mode.get(), self.strength.get(), self.dpi.get(), None))
            except Exception as e:
                errs.append("%s: %s" % (os.path.basename(f), e))
            self.after(0, lambda i=i: (self.pb.config(value=i), self.status.config(text="Done %d/%d" % (i, len(self.files)))))
        def fin():
            self.btn.config(state="normal")
            msg = "Finished: %d file(s)." % len(outs)
            if errs: msg += "\n\nErrors:\n" + "\n".join(errs)
            messagebox.showinfo("PrintClean", msg)
            if outs: os.startfile(os.path.dirname(outs[0])) if hasattr(os, "startfile") else None
        self.after(0, fin)

if __name__ == "__main__":
    App().mainloop()
