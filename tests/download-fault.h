#pragma once
#include <windows.h>
#include <objidl.h>
#include "tp_stub.h"
// Only the separate fault-injection build uses this wrapper.
class DownloadFaultStream : public IStream {
    IStream *inner;
    unsigned mode;
    unsigned calls = 0;
    ULONG refs = 1;
public:
    DownloadFaultStream(IStream *s, unsigned m) : inner(s), mode(m) {}
    ~DownloadFaultStream() { inner->Release(); }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID, void **p) override { *p = nullptr; return E_NOINTERFACE; }
    ULONG STDMETHODCALLTYPE AddRef() override { return ++refs; }
    ULONG STDMETHODCALLTYPE Release() override { ULONG r = --refs; if (!r) delete this; return r; }
    HRESULT STDMETHODCALLTYPE Read(void *p, ULONG n, ULONG *r) override { return inner->Read(p,n,r); }
    HRESULT STDMETHODCALLTYPE Write(const void *data, ULONG size, ULONG *written) override {
        *written = 0;
        ++calls;
        if (mode == 2) return inner->Write(data, size < 37 ? size : 37, written);
        if ((mode == 3 || mode == 4) && calls == 1)
            return inner->Write(data, size < 17 ? size : 17, written);
        if (mode == 5) { *written = size + 1; return S_OK; }
        return (mode == 0 || mode == 3) ? S_OK : STG_E_MEDIUMFULL;
    }
    HRESULT STDMETHODCALLTYPE Seek(LARGE_INTEGER p, DWORD o, ULARGE_INTEGER *n) override { return inner->Seek(p,o,n); }
    HRESULT STDMETHODCALLTYPE SetSize(ULARGE_INTEGER n) override { return inner->SetSize(n); }
    HRESULT STDMETHODCALLTYPE CopyTo(IStream *s, ULARGE_INTEGER n, ULARGE_INTEGER *r, ULARGE_INTEGER *w) override { return inner->CopyTo(s,n,r,w); }
    HRESULT STDMETHODCALLTYPE Commit(DWORD f) override { return inner->Commit(f); }
    HRESULT STDMETHODCALLTYPE Revert() override { return inner->Revert(); }
    HRESULT STDMETHODCALLTYPE LockRegion(ULARGE_INTEGER p, ULARGE_INTEGER n, DWORD f) override { return inner->LockRegion(p,n,f); }
    HRESULT STDMETHODCALLTYPE UnlockRegion(ULARGE_INTEGER p, ULARGE_INTEGER n, DWORD f) override { return inner->UnlockRegion(p,n,f); }
    HRESULT STDMETHODCALLTYPE Stat(STATSTG *s, DWORD f) override { return inner->Stat(s,f); }
    HRESULT STDMETHODCALLTYPE Clone(IStream **s) override { return inner->Clone(s); }
};
inline IStream *downloadTestCreateStream(const ttstr &name, tjs_uint32 flags) {
    IStream *s = TVPCreateIStream(name, flags);
    if (s && wcsstr(name.c_str(), L"fault-zero.bin")) return new DownloadFaultStream(s, 0);
    if (s && wcsstr(name.c_str(), L"fault-write.bin")) return new DownloadFaultStream(s, 1);
    if (s && wcsstr(name.c_str(), L"fault-short.bin")) return new DownloadFaultStream(s, 2);
    if (s && wcsstr(name.c_str(), L"fault-partial-zero.bin")) return new DownloadFaultStream(s, 3);
    if (s && wcsstr(name.c_str(), L"fault-partial-write.bin")) return new DownloadFaultStream(s, 4);
    if (s && wcsstr(name.c_str(), L"fault-oversized.bin")) return new DownloadFaultStream(s, 5);
    return s;
}
#define TVPCreateIStream downloadTestCreateStream
