import win32api
import win32con
import win32gui
import win32print
import threading
import time
import sys

# 不使用 logging，直接執行清除作業

# --------------------------------------------------
# 列印監控類別
# --------------------------------------------------
class PrintMonitor:
    def __init__(self):
        self.running = False
        self.monitor_thread = None
        
    def start_monitoring(self):
        """開始監控列印作業"""
        self.running = True
        self.monitor_thread = threading.Thread(target=self._monitor_print_jobs)
        self.monitor_thread.daemon = True
        self.monitor_thread.start()
        
    def stop_monitoring(self):
        """停止監控列印作業"""
        self.running = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=2)
        
    def _monitor_print_jobs(self):
        """監控列印作業的主迴圈"""
        while self.running:
            try:
                self._check_and_clear_print_errors()
                time.sleep(5)  # 每5秒檢查一次
            except Exception as e:
                time.sleep(10)  # 發生錯誤時等待10秒再重試
                
    def _check_and_clear_print_errors(self):
        """檢查並清除列印錯誤"""
        try:
            # 取得所有印表機
            printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
            
            for printer in printers:
                printer_name = printer[2]
                try:
                    # 開啟印表機
                    printer_handle = win32print.OpenPrinter(printer_name)
                    
                    # 取得印表機狀態
                    printer_info = win32print.GetPrinter(printer_handle, 2)
                    printer_status = printer_info['Status']
                    
                    # 檢查是否有錯誤狀態
                    if self._has_print_error(printer_status):
                        self._clear_print_queue(printer_handle, printer_name)
                        
                    # 檢查列印佇列中的錯誤作業
                    self._clear_error_jobs(printer_handle, printer_name)
                    
                    win32print.ClosePrinter(printer_handle)
                    
                except Exception as e:
                    pass  # 忽略個別印表機錯誤
                    
        except Exception as e:
            pass  # 忽略列舉錯誤
            
    def _has_print_error(self, status):
        """檢查印表機是否有錯誤狀態"""
        error_flags = [
            win32print.PRINTER_STATUS_ERROR,
            win32print.PRINTER_STATUS_PAPER_JAM,
            win32print.PRINTER_STATUS_PAPER_OUT,
            win32print.PRINTER_STATUS_OUTPUT_BIN_FULL,
            win32print.PRINTER_STATUS_NOT_AVAILABLE,
            win32print.PRINTER_STATUS_NO_TONER,
            win32print.PRINTER_STATUS_OUT_OF_MEMORY,
            win32print.PRINTER_STATUS_DOOR_OPEN,
            win32print.PRINTER_STATUS_SERVER_UNKNOWN,
        ]
        return any(status & flag for flag in error_flags)
        
    def _clear_print_queue(self, printer_handle, printer_name):
        """清除印表機佇列"""
        try:
            # 暫停印表機
            win32print.SetPrinter(printer_handle, 0, None, win32print.PRINTER_CONTROL_PAUSE)
            time.sleep(1)
            
            # 清除所有作業
            jobs = win32print.EnumJobs(printer_handle, 0, -1, 1)
            for job in jobs:
                try:
                    win32print.SetJob(printer_handle, job['JobId'], 0, None, win32print.JOB_CONTROL_DELETE)
                except Exception as e:
                    pass  # 忽略個別作業刪除錯誤
            
            # 恢復印表機
            win32print.SetPrinter(printer_handle, 0, None, win32print.PRINTER_CONTROL_RESUME)
            
        except Exception as e:
            pass  # 忽略清除錯誤
            
    def _clear_error_jobs(self, printer_handle, printer_name):
        """清除有錯誤的列印作業"""
        try:
            jobs = win32print.EnumJobs(printer_handle, 0, -1, 1)
            for job in jobs:
                job_status = job['Status']
                # 檢查作業是否有錯誤狀態
                error_flags = [
                    win32print.JOB_STATUS_ERROR,
                    win32print.JOB_STATUS_OFFLINE,
                    win32print.JOB_STATUS_PAPEROUT,
                    win32print.JOB_STATUS_BLOCKED_DEVQ,
                ]
                
                if any(job_status & flag for flag in error_flags):
                    try:
                        win32print.SetJob(printer_handle, job['JobId'], 0, None, win32print.JOB_CONTROL_DELETE)
                    except Exception as e:
                        pass  # 忽略個別作業刪除錯誤
                        
        except Exception as e:
            pass  # 忽略檢查錯誤

# --------------------------------------------------
# 利用 pywin32 建立系統托盤圖示
# --------------------------------------------------
class SysTrayIcon:
    def __init__(self, icon, hover_text, on_quit_callback):
        self.icon = icon
        self.hover_text = hover_text
        self.on_quit_callback = on_quit_callback
        self.hwnd = None
        self.notify_id = None

    def create_window(self):
        # 註冊隱藏窗口類別
        message_map = {
            win32con.WM_DESTROY: self.on_destroy,
            win32con.WM_COMMAND: self.on_command,
            win32con.WM_USER + 20: self.on_taskbar_notify,
        }
        wc = win32gui.WNDCLASS()
        hinst = wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = "SysTrayIconPy"
        wc.lpfnWndProc = message_map
        try:
            win32gui.RegisterClass(wc)
        except Exception as e:
            if hasattr(e, 'winerror') and e.winerror == 1410:
                pass
            else:
                raise
        self.hwnd = win32gui.CreateWindow(
            wc.lpszClassName,
            "SysTrayIcon",
            win32con.WS_OVERLAPPED | win32con.WS_SYSMENU,
            0, 0, win32con.CW_USEDEFAULT, win32con.CW_USEDEFAULT,
            0, 0, hinst, None
        )
        # 加入系統托盤圖示
        icon_flags = win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE
        if self.icon:
            try:
                hicon = win32gui.LoadImage(hinst, self.icon, win32con.IMAGE_ICON, 0, 0, icon_flags)
            except Exception:
                hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
        else:
            hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
        flags = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        nid = (self.hwnd, 0, flags, win32con.WM_USER + 20, hicon, self.hover_text)
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, nid)
        self.notify_id = nid
        # 啟動訊息迴圈
        win32gui.PumpMessages()

    def on_destroy(self, hwnd, msg, wparam, lparam):
        if self.notify_id:
            try:
                win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, self.notify_id)
            except Exception as e:
                pass  # 忽略移除托盤圖示錯誤
            self.notify_id = None
        win32gui.PostQuitMessage(0)
        return 0

    def on_command(self, hwnd, msg, wparam, lparam):
        if wparam == 1023:
            # 重新啟動程式而不是退出
            # 先移除托盤圖示
            if self.notify_id:
                try:
                    win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, self.notify_id)
                except Exception as e:
                    pass  # 忽略移除托盤圖示錯誤
                self.notify_id = None
            # 重新啟動程式
            import subprocess
            import sys
            subprocess.Popen([sys.executable] + sys.argv)
            # 關閉當前程式
            win32gui.DestroyWindow(hwnd)
        return 0

    def on_taskbar_notify(self, hwnd, msg, wparam, lparam):
        if lparam == win32con.WM_RBUTTONUP:
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, win32con.MF_STRING, 1023, "重新啟動")
            pos = win32gui.GetCursorPos()
            win32gui.SetForegroundWindow(hwnd)
            win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN, pos[0], pos[1], 0, hwnd, None)
            return 0
        elif lparam == win32con.WM_LBUTTONDBLCLK:
            # 雙擊顯示狀態訊息，而不是關閉程式
            import win32api
            win32api.MessageBox(0, "Print Monitor 正在運行中", "Print Monitor", 0)
            return 0
        return 0

# 範例主程式
if __name__ == "__main__":
    # 建立列印監控實例
    print_monitor = PrintMonitor()
    
    def on_quit():
        print_monitor.stop_monitoring()
        sys.exit()
    
    # 啟動列印監控
    print_monitor.start_monitoring()
    
    # 建立系統托盤
    tray = SysTrayIcon(None, "Print Monitor - 執行中", on_quit)
    tray.create_window()