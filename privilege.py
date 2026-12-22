import ctypes as c
from ctypes import wintypes as w
k=c.WinDLL('kernel32',use_last_error=True)
adv=c.WinDLL('advapi32',use_last_error=True)
k.OpenProcess.restype=w.HANDLE
k.OpenProcess.argtypes=(w.DWORD,w.BOOL,w.DWORD)
k.CloseHandle.argtypes=(w.HANDLE,)
adv.OpenProcessToken.argtypes=w.HANDLE,w.DWORD,c.POINTER(w.HANDLE)
adv.GetTokenInformation.argtypes=w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)
def elevated(pid):
    process=k.OpenProcess(0x1000,False,pid)
    if not process: return None
    token=w.HANDLE()
    try:
        if not adv.OpenProcessToken(process,8,c.byref(token)): return None
        flag,length=w.DWORD(),w.DWORD()
        if not adv.GetTokenInformation(token,20,c.byref(flag),4,c.byref(length)):return None
        return bool(flag.value)
    finally:
        if token.value:k.CloseHandle(token)
        k.CloseHandle(process)
if __name__=='__main__':
    import sys,os
    for pid in [os.getpid()]+[int(x) for x in sys.argv[1:]]:
        print(pid,'elevated',elevated(pid),'error',c.get_last_error())
