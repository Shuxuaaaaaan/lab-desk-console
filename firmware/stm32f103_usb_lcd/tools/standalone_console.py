import os, sys, time, queue, threading, struct, zlib, json, traceback
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk
import serial
from serial.tools import list_ports
import cv2, psutil

ROOT=Path(__file__).resolve().parent
W,H=128,64

def font(size):
    for path in (r'C:\Windows\Fonts\msyh.ttc',r'C:\Windows\Fonts\simhei.ttf',r'C:\Windows\Fonts\arial.ttf'):
        if os.path.exists(path): return ImageFont.truetype(path,size)
    return ImageFont.load_default()

def monochrome(image, threshold=128, invert=False, fit='contain'):
    image=ImageOps.exif_transpose(image).convert('RGBA')
    bg=Image.new('RGBA', image.size, 'white'); bg.alpha_composite(image)
    image=bg.convert('L')
    if fit=='cover': image=ImageOps.fit(image,(W,H),method=Image.Resampling.LANCZOS)
    else: image=ImageOps.pad(image,(W,H),method=Image.Resampling.LANCZOS,color=255)
    if invert: image=ImageOps.invert(image)
    return image.point(lambda x: 0 if x<threshold else 255,mode='1')

def encode(im):
    return ImageOps.invert(im.convert('L')).convert('1',dither=Image.Dither.NONE).tobytes()

def render_text(content,size):
    im=Image.new('L',(W,H),255);d=ImageDraw.Draw(im);f=font(size);y=0
    for paragraph in content.replace('\r','').split('\n'):
        line=''
        for ch in paragraph:
            if line and d.textlength(line+ch,font=f)>W:
                d.text((0,y),line,font=f,fill=0,stroke_width=0); y+=size+2; line=''
            line+=ch
        d.text((0,y),line,font=f,fill=0);y+=size+2
        if y>=H: break
    return im

class SerialWorker:
    def __init__(self, notify):
        self.notify=notify;self.commands=queue.Queue();self.latest=None;self.lock=threading.Lock();self.closed=False;self.port=None;self.connected=False;self.brightness=50;self.current_frame=bytes(1024)
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def post(self,op,value=None): self.commands.put((op,value))
    def frame(self,data):
        with self.lock:
            need_wake=self.latest is None
            self.latest=data
        if need_wake:self.commands.put(('wake',None))
    def drop_frame(self):
        with self.lock: self.latest=None
    def read(self,expected,timeout=5):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            line=self.port.readline().decode('ascii','replace').strip()
            if line==expected: return
            if line.startswith('ERR'): raise RuntimeError(line)
        raise TimeoutError('设备响应超时，请检查连接或重启开发板')
    def sendcmd(self,command,expected):
        self.port.write((command+'\n').encode('ascii'));self.read(expected)
    def synchronize(self):
        # An interrupted binary frame times out on the device after two seconds.
        self.port.reset_input_buffer()
        for attempt in range(2):
            if attempt:time.sleep(2.2);self.port.reset_input_buffer()
            self.port.write(b'\nPING\n')
            deadline=time.monotonic()+(1.5 if attempt==0 else 4.0)
            while time.monotonic()<deadline:
                if self.port.readline().strip()==b'OK PONG': return
        raise TimeoutError('设备未响应，请重新连接或复位开发板')
    def run(self):
        while not self.closed:
            try:
                try: op,arg=self.commands.get(timeout=.01)
                except queue.Empty: op,arg=None,None
                if op=='connect':
                    if self.port: self.port.close()
                    self.connected=False;self.port=serial.Serial(arg,921600,timeout=.25,write_timeout=3)
                    self.synchronize();self.connected=True;self.notify('connected',arg)
                elif op=='disconnect':
                    self.drop_frame();self.connected=False
                    if self.port:self.port.close();self.port=None
                    self.notify('disconnected','已断开')
                elif op=='brightness' and self.connected:
                    self.brightness=arg
                    with self.lock:
                        if self.latest is None:self.latest=self.current_frame
                    self.notify('message',f'背光亮度 {arg}%')
                elif op=='clear' and self.connected:
                    with self.lock:self.latest=bytes(1024)
                    self.notify('message','屏幕已清除')
                if not self.connected: continue
                with self.lock: data=self.latest;self.latest=None
                if data is not None:
                    start=time.perf_counter();payload=bytes([self.brightness])+data
                    self.port.write(b'FRAME\n'+payload+struct.pack('<I',zlib.crc32(payload)))
                    self.read('OK FRAME',8);self.current_frame=data;self.notify('frame',time.perf_counter()-start)
            except Exception as e:
                self.connected=False
                if self.port:
                    try:self.port.close()
                    except Exception:pass
                    self.port=None
                self.drop_frame();self.notify('error',str(e))
        if self.port:self.port.close()

class App(tk.Tk):
    def __init__(self):
        super().__init__();self.title('点阵屏控制台');self.geometry('1110x760');self.minsize(940,650)
        self.configure(bg='#eef2f6');self.events=queue.Queue();self.worker=SerialWorker(lambda a,b:self.events.put((a,b)))
        self.port=tk.StringVar();self.status=tk.StringVar(value='未连接');self.speed=tk.StringVar(value='帧耗时 --');self.mode='idle';self.source=None;self.cap=None;self.preview_photo=None;self.video_path=None;self.video_started=0;self.video_fps=0;self.video_total=0;self.last_frame=-1;self.net_last=psutil.net_io_counters();self.net_time=time.monotonic();psutil.cpu_percent(None)
        self.threshold=tk.IntVar(value=145);self.invert=tk.BooleanVar(value=False);self.fit=tk.StringVar(value='完整画面');self.bright=tk.IntVar(value=50);self.target_fps=tk.IntVar(value=15);self.loop=tk.BooleanVar(value=True);self.text_size=tk.IntVar(value=12)
        self.build();self.refresh_ports();self.protocol('WM_DELETE_WINDOW',self.close);self.after(50,self.poll);self.after(40,self.tick)
    def build(self):
        style=ttk.Style();style.theme_use('clam');style.configure('TFrame',background='#eef2f6');style.configure('TLabel',background='#eef2f6',foreground='#263549',font=('Microsoft YaHei UI',10));style.configure('TButton',font=('Microsoft YaHei UI',10),padding=(10,6));style.configure('TNotebook',background='#eef2f6',borderwidth=0);style.configure('TNotebook.Tab',font=('Microsoft YaHei UI',10),padding=(16,9));style.configure('Title.TLabel',font=('Microsoft YaHei UI',20,'bold'));style.configure('Hint.TLabel',foreground='#61748a',font=('Microsoft YaHei UI',9));style.configure('Status.TLabel',foreground='#175d8c',font=('Microsoft YaHei UI',10,'bold'))
        outer=ttk.Frame(self,padding=18);outer.pack(fill='both',expand=True)
        top=ttk.Frame(outer);top.pack(fill='x');ttk.Label(top,text='点阵屏控制台',style='Title.TLabel').pack(side='left');ttk.Label(top,text='128 × 64  ·  USB 虚拟串口',style='Hint.TLabel').pack(side='left',padx=16)
        bar=ttk.Frame(outer);bar.pack(fill='x',pady=(16,10));ttk.Label(bar,text='设备端口').pack(side='left');self.ports=ttk.Combobox(bar,textvariable=self.port,width=13,state='readonly');self.ports.pack(side='left',padx=8);ttk.Button(bar,text='刷新',command=self.refresh_ports).pack(side='left');self.connect_btn=ttk.Button(bar,text='连接屏幕',command=self.toggle);self.connect_btn.pack(side='left',padx=8);ttk.Label(bar,textvariable=self.status,style='Status.TLabel').pack(side='left',padx=10);ttk.Label(bar,textvariable=self.speed,style='Hint.TLabel').pack(side='right')
        body=ttk.Frame(outer);body.pack(fill='both',expand=True);left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True,padx=(0,14));right=ttk.Frame(body,width=430);right.pack(side='right',fill='both');right.pack_propagate(False)
        self.tabs=ttk.Notebook(left);self.tabs.pack(fill='both',expand=True)
        for title,method in [('图片',self.image_tab),('视频',self.video_tab),('文字',self.text_tab),('系统状态',self.stats_tab)]:
            tab=ttk.Frame(self.tabs,padding=16);self.tabs.add(tab,text=title);method(tab)
        ttk.Label(right,text='屏幕预览',font=('Microsoft YaHei UI',13,'bold')).pack(anchor='w');ttk.Label(right,text='预览为目标点阵，实际效果取决于刷新速度和对比度。',style='Hint.TLabel',wraplength=410).pack(anchor='w',pady=(2,8));self.preview=tk.Label(right,bg='#192a3a',width=384,height=192);self.preview.pack(anchor='w');self.show_preview(Image.new('1',(128,64),1))
        options=ttk.LabelFrame(right,text='显示设置',padding=12);options.pack(fill='x',pady=16);row=ttk.Frame(options);row.pack(fill='x');ttk.Label(row,text='黑白阈值').pack(side='left');ttk.Scale(row,from_=0,to=255,variable=self.threshold,command=lambda _:self.rerender()).pack(side='left',fill='x',expand=True,padx=8);ttk.Checkbutton(options,text='黑白反转',variable=self.invert,command=self.rerender).pack(anchor='w',pady=5)
        row=ttk.Frame(options);row.pack(fill='x');ttk.Label(row,text='画面适配').pack(side='left');ttk.Combobox(row,textvariable=self.fit,values=['完整画面','填满屏幕'],state='readonly',width=12).pack(side='left',padx=10)
        row=ttk.Frame(options);row.pack(fill='x',pady=(8,0));ttk.Label(row,text='背光亮度').pack(side='left');self.bright_scale=ttk.Scale(row,from_=0,to=100,variable=self.bright,command=self.bright_change);self.bright_scale.pack(side='left',fill='x',expand=True,padx=8);self.bright_label=ttk.Label(row,text='50%');self.bright_label.pack(side='left');self.bright_job=None
        buttons=ttk.Frame(right);buttons.pack(fill='x');ttk.Button(buttons,text='停止播放',command=self.stop).pack(side='left');ttk.Button(buttons,text='清除屏幕',command=self.clear).pack(side='left',padx=8)
        self.info=tk.StringVar(value='连接屏幕后选择图片、视频、文字或系统状态。');ttk.Label(right,textvariable=self.info,wraplength=405,style='Hint.TLabel').pack(anchor='w',pady=14)
    def image_tab(self,tab):
        ttk.Label(tab,text='图片显示',font=('Microsoft YaHei UI',14,'bold')).pack(anchor='w');ttk.Label(tab,text='选择图片后发送到点阵屏；支持常见图片格式。',style='Hint.TLabel').pack(anchor='w',pady=8);ttk.Button(tab,text='选择图片…',command=self.choose_image).pack(anchor='w',pady=8);self.image_name=tk.StringVar(value='尚未选择图片');ttk.Label(tab,textvariable=self.image_name,wraplength=500).pack(anchor='w',pady=8);ttk.Button(tab,text='发送图片',command=self.send_image).pack(anchor='w',pady=10)
    def video_tab(self,tab):
        ttk.Label(tab,text='视频播放',font=('Microsoft YaHei UI',14,'bold')).pack(anchor='w');ttk.Label(tab,text='自动转换为黑白点阵；按实际速度跳帧，不播放声音。',style='Hint.TLabel',wraplength=500).pack(anchor='w',pady=8);ttk.Button(tab,text='选择视频…',command=self.choose_video).pack(anchor='w',pady=8);self.video_name=tk.StringVar(value='尚未选择视频');ttk.Label(tab,textvariable=self.video_name,wraplength=500).pack(anchor='w',pady=8);row=ttk.Frame(tab);row.pack(anchor='w',pady=8);ttk.Label(row,text='目标帧率').pack(side='left');ttk.Spinbox(row,from_=1,to=30,textvariable=self.target_fps,width=5).pack(side='left',padx=8);ttk.Checkbutton(row,text='循环播放',variable=self.loop).pack(side='left',padx=12);ttk.Button(tab,text='播放视频',command=self.start_video).pack(anchor='w',pady=8);self.video_progress=tk.StringVar(value='');ttk.Label(tab,textvariable=self.video_progress,style='Hint.TLabel').pack(anchor='w',pady=8)
    def text_tab(self,tab):
        ttk.Label(tab,text='文字显示',font=('Microsoft YaHei UI',14,'bold')).pack(anchor='w');ttk.Label(tab,text='支持中文和换行，使用电脑字体绘制到屏幕。',style='Hint.TLabel').pack(anchor='w',pady=8);self.textbox=tk.Text(tab,height=6,width=45,font=('Microsoft YaHei UI',12),relief='solid',borderwidth=1);self.textbox.pack(fill='x',pady=8);self.textbox.insert('1.0','你好，STM32！\n点阵屏控制台');row=ttk.Frame(tab);row.pack(anchor='w');ttk.Label(row,text='字体大小').pack(side='left');ttk.Spinbox(row,from_=8,to=24,textvariable=self.text_size,width=5).pack(side='left',padx=8);ttk.Button(tab,text='发送文字',command=self.send_text).pack(anchor='w',pady=12)
    def stats_tab(self,tab):
        ttk.Label(tab,text='电脑系统状态',font=('Microsoft YaHei UI',14,'bold')).pack(anchor='w');ttk.Label(tab,text='在屏幕上显示 CPU、内存、系统盘占用和网络速率，每秒更新。',style='Hint.TLabel',wraplength=480).pack(anchor='w',pady=8);ttk.Button(tab,text='开始显示系统状态',command=self.start_stats).pack(anchor='w',pady=12);ttk.Label(tab,text='需要让控制台保持运行。GPU 指标暂不包含在内。',style='Hint.TLabel').pack(anchor='w')
    def refresh_ports(self):
        ports=list(list_ports.comports());values=[p.device for p in ports];self.ports['values']=values
        if self.port.get() not in values:self.port.set(next((p.device for p in ports if p.vid==0x0483 and p.pid==0x5740),values[0] if values else ''))
    def toggle(self):
        if self.worker.connected:self.stop();self.worker.post('disconnect');self.status.set('正在断开…')
        elif self.port.get():self.status.set('正在连接…');self.worker.post('connect',self.port.get())
        else:messagebox.showwarning('没有设备','请连接开发板并刷新端口。')
    def poll(self):
        while True:
            try: typ,val=self.events.get_nowait()
            except queue.Empty:break
            if typ=='connected':self.status.set('已连接 '+val);self.connect_btn.config(text='断开连接');self.info.set('设备已连接，可以发送画面。')
            elif typ=='disconnected':self.status.set('未连接');self.connect_btn.config(text='连接屏幕')
            elif typ=='error':self.status.set('连接异常');self.connect_btn.config(text='连接屏幕');self.mode='idle';self.info.set('通信失败：'+val)
            elif typ=='message':self.info.set(val)
            elif typ=='frame':self.speed.set(f'最近一帧发送耗时 {val*1000:.0f} ms')
        self.after(50,self.poll)
    def require(self):
        if not self.worker.connected:messagebox.showinfo('请先连接','请先选择设备端口并连接屏幕。');return False
        return True
    def show_preview(self,im):
        img=im.convert('L').resize((384,192),Image.Resampling.NEAREST);self.preview_photo=ImageTk.PhotoImage(img);self.preview.config(image=self.preview_photo)
    def display(self,image):
        im=monochrome(image,self.threshold.get(),self.invert.get(),'cover' if self.fit.get()=='填满屏幕' else 'contain');self.show_preview(im);self.worker.frame(encode(im))
    def choose_image(self):
        path=filedialog.askopenfilename(filetypes=[('图片','*.png *.jpg *.jpeg *.bmp *.gif *.webp'),('所有文件','*.*')])
        if path:
            try:self.source=Image.open(path).copy();self.image_name.set(path);self.show_preview(monochrome(self.source,self.threshold.get(),self.invert.get()))
            except Exception as e:messagebox.showerror('无法打开图片',str(e))
    def send_image(self):
        if self.source is None:messagebox.showinfo('选择图片','请先选择图片。');return
        if self.require():self.stop();self.display(self.source);self.info.set('图片已加入发送队列。')
    def rerender(self):
        if hasattr(self,'preview') and self.source is not None and self.mode=='idle':self.show_preview(monochrome(self.source,self.threshold.get(),self.invert.get()))
    def choose_video(self):
        path=filedialog.askopenfilename(filetypes=[('视频','*.mp4 *.avi *.mov *.mkv *.webm *.m4v'),('所有文件','*.*')])
        if path:self.video_path=path;self.video_name.set(path)
    def start_video(self):
        if not self.video_path:messagebox.showinfo('选择视频','请先选择视频。');return
        if not self.require():return
        self.stop();self.cap=cv2.VideoCapture(self.video_path)
        if not self.cap.isOpened():self.cap.release();self.cap=None;messagebox.showerror('无法打开视频','请检查文件格式或文件是否损坏。');return
        self.video_fps=self.cap.get(cv2.CAP_PROP_FPS) or 25;self.video_total=int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT));self.video_started=time.monotonic();self.last_frame=-1;self.next_video_tick=0;self.mode='video';self.info.set('视频播放中；屏幕跟不上时会自动跳帧。')
    def send_text(self):
        if self.require():
            try:size=max(8,min(24,int(self.text_size.get())))
            except Exception:messagebox.showerror('字体大小','请输入 8 到 24 的整数。');return
            self.stop();self.display(render_text(self.textbox.get('1.0','end-1c'),size));self.info.set('文字已加入发送队列。')
    def start_stats(self):
        if self.require():self.stop();self.mode='stats';self.last_stats=0;self.net_last=psutil.net_io_counters();self.net_time=time.monotonic();self.info.set('正在显示本机系统状态。')
    def make_stats(self):
        now=time.monotonic();n=psutil.net_io_counters();dt=max(now-self.net_time,.1);rx=(n.bytes_recv-self.net_last.bytes_recv)/dt/1024;tx=(n.bytes_sent-self.net_last.bytes_sent)/dt/1024;self.net_last=n;self.net_time=now
        mem=psutil.virtual_memory();disk=psutil.disk_usage(os.environ.get('SystemDrive','C:')+'\\');im=Image.new('L',(128,64),255);d=ImageDraw.Draw(im);f=font(11)
        for i,line in enumerate([f'CPU  {psutil.cpu_percent(None):5.1f}%',f'RAM  {mem.percent:5.1f}%',f'DISK {disk.percent:5.1f}%',f'NET D{rx:.0f} U{tx:.0f}K/s']):d.text((0,i*15),line,font=f,fill=0)
        return im
    def tick(self):
        try:
            now=time.monotonic()
            if self.mode=='video' and self.cap:
                try: rate=max(1,min(30,int(self.target_fps.get())))
                except Exception:rate=15
                if now>=self.next_video_tick:
                    self.next_video_tick = (self.next_video_tick + (int((now-self.next_video_tick)*rate)+1)/rate) if self.next_video_tick else (now+1/rate)
                    index=int((now-self.video_started)*self.video_fps)
                    if self.video_total and index>=self.video_total:
                        if self.loop.get():self.video_started=now;index=0;self.last_frame=-1;self.cap.set(cv2.CAP_PROP_POS_FRAMES,0)
                        else:self.stop();self.info.set('视频播放结束。');self.after(5,self.tick);return
                    if index!=self.last_frame:
                        if index!=self.last_frame+1:self.cap.set(cv2.CAP_PROP_POS_FRAMES,index)
                        ok,arr=self.cap.read();self.last_frame=index
                        if ok:self.display(Image.fromarray(cv2.cvtColor(arr,cv2.COLOR_BGR2RGB)));self.video_progress.set(f'时间 {(now-self.video_started):.1f} 秒 · 源帧 {index}')
                        else:
                            if self.loop.get():self.video_started=now;self.last_frame=-1;self.cap.set(cv2.CAP_PROP_POS_FRAMES,0)
                            else:self.stop();self.info.set('视频读取结束。')
            elif self.mode=='stats' and now-self.last_stats>=1:
                self.last_stats=now;self.display(self.make_stats())
        except Exception as e:self.stop();self.info.set('处理失败：'+str(e))
        self.after(5,self.tick)
    def stop(self):
        self.mode='idle';self.worker.drop_frame()
        if self.cap:self.cap.release();self.cap=None
    def clear(self):
        if self.require():self.stop();self.worker.post('clear');self.show_preview(Image.new('1',(128,64),1))
    def bright_change(self,_):
        if not hasattr(self,'bright_label'):return
        value=int(self.bright.get());self.bright_label.config(text=f'{value}%')
        if self.bright_job:self.after_cancel(self.bright_job)
        if self.worker.connected:self.bright_job=self.after(180,lambda:self.worker.post('brightness',int(self.bright.get())))
    def close(self):
        self.stop();self.worker.closed=True;self.destroy()

if __name__=='__main__': App().mainloop()
