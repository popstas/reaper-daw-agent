# Window "Project Load Options" (Ctrl+Shift was held while a project was loading): answer No = load with FX online.
# Runs in the user's session (scheduled task), waits for 30 s of idle, presses only this button of this dialog of reaper.exe.
Add-Type @"
using System; using System.Text; using System.Runtime.InteropServices;
public class D { public delegate bool P(IntPtr h, IntPtr l);
[StructLayout(LayoutKind.Sequential)] public struct LI { public uint s; public uint t; }
[DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LI l);
[DllImport("user32.dll")] static extern bool EnumWindows(P p, IntPtr l);
[DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
[DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
[DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
[DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr FindWindowEx(IntPtr p, IntPtr a, string c, string t);
[DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
public static uint Idle(){var l=new LI();l.s=8;GetLastInputInfo(ref l);return (uint)Environment.TickCount-l.t;}
public static string No(uint pid){string r="no dialog";EnumWindows((h,x)=>{uint q;GetWindowThreadProcessId(h,out q);if(q==pid&&IsWindowVisible(h)){var s=new StringBuilder(200);GetWindowText(h,s,200);if(s.ToString()=="Project Load Options"){var b=FindWindowEx(h,IntPtr.Zero,"Button","&No");if(b!=IntPtr.Zero){PostMessage(b,0x00F5,IntPtr.Zero,IntPtr.Zero);r="pressed No";}}}return true;},IntPtr.Zero);return r;}}
"@
$f="$HOME\zz-dlg.txt"; $t=0
while([D]::Idle() -lt 30000 -and $t -lt 300){ Start-Sleep 1; $t++ }
if([D]::Idle() -lt 30000){ "user busy" | Out-File -Encoding ascii $f; exit }
[D]::No([uint32](Get-Process reaper | Select-Object -First 1).Id) + " idle_ms " + [D]::Idle() + " waited " + $t | Out-File -Encoding ascii $f
