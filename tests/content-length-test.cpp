#include "../HttpConnection.h"
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); std::exit(1); } } while(0)

// Exercise the actual HTTP length interpretation without publishing its parser.
class Connection : public HttpConnection {
public:
    Connection() : HttpConnection(_T("length-test")) {}
    void headers(const TCHAR *value) {
        responseHeaders.clear();
        if (value) responseHeaders[_T("cOnTeNt-LeNgTh")] = value;
        updateContentLength();
    }
    void duplicate() { responseHeaders[_T("CONTENT-LENGTH")]=_T("1"); updateContentLength(); }
    bool hasLength() const { return validContentLength; }
    void closeHandle() override {}
    void abortRequest() override {}
    bool open(const TCHAR*,const TCHAR*,const TCHAR*,const TCHAR*) override { return true; }
    int request(RequestCallback,RetryCallback,void*) override { return ERROR_NONE; }
    void queryInfo() override {}
    int response(ResponseCallback,void*) override { return ERROR_NONE; }
    bool isValid() const override { return true; }
};
int main() {
    CHECK(sizeof(void*)==4);
    Connection c;
    CHECK(c.getContentLength()==0);
    for(auto value : { _T("0"), _T("4294967295"), _T("4294967296"),
                      _T(" \t4294967297 \t"), _T("9223372036854775807") }) {
        c.headers(value);
        CHECK(c.hasLength());
        CHECK(c.getContentLength()==_tcstoi64(value,nullptr,10));
        CHECK(c.getDeclaredContentLength()==c.getContentLength());
    }
    c.clearParam();
    CHECK(c.getContentLength()==9223372036854775807LL);
    c.headers(nullptr);
    CHECK(c.getDeclaredContentLength()==-1 && c.getContentLength()==0 && !c.hasLength());
    for(auto value : { _T(""), _T("-1"), _T("+1"), _T("1x"), _T("1, 1"),
                      _T("1 2"), _T("\n1"), _T("1\r"), _T("9223372036854775808") }) {
        c.headers(value);
        CHECK(c.getDeclaredContentLength()==-1 && c.getContentLength()==0 && !c.hasLength());
    }
    c.headers(_T("2")); c.duplicate();
    CHECK(c.getDeclaredContentLength()==-1 && !c.hasLength());
    c.headers(_T("0"));
    CHECK(c.getContentLength()==0 && c.hasLength());
    std::puts("PASS Win32 HTTP Content-Length: case-insensitive lookup, 4GB/INT64 boundaries, invalid/absent/empty values, reset semantics");
}
