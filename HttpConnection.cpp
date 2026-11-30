#include "HttpConnection.h"
#include <limits>

namespace {
// Parse as signed 64-bit to match TJS integers. Unknown/malformed is -1;
// an explicitly empty response remains distinguishable from unknown length.
long long parseDownloadLength(const TCHAR *text) {
    if (!text) return -1;
    while (*text == _T(' ') || *text == _T('\t')) ++text;
    if (*text < _T('0') || *text > _T('9')) return -1;
    long long length = 0;
    while (*text >= _T('0') && *text <= _T('9')) {
        unsigned digit = *text++ - _T('0');
        if (length > ((std::numeric_limits<long long>::max)() - digit) / 10) return -1;
        length = length * 10 + digit;
    }
    while (*text == _T(' ') || *text == _T('\t')) ++text;
    return *text ? -1 : length;
}
} // namespace

// The raw declared length stays separate from the legacy EOF fallback.
long long HttpConnection::getDeclaredContentLength() const {
	long long length = -1;
	bool found = false;
	for (const auto &field : responseHeaders) {
		if (_tcsicmp(field.first.c_str(), _T("Content-Length")) == 0) {
			if (found) return -1;
			found = true;
			length = parseDownloadLength(field.second.c_str());
		}
	}
	return length;
}

void HttpConnection::updateContentLength() {
	long long declared = getDeclaredContentLength();
	validContentLength = declared >= 0;
	contentLength = validContentLength ? declared : 0;
}


/**
 * Content-Type をパースして ContentType と encoding 指定を取得
 * @param buf バッファ
 * @param length バッファサイズ
 * @param contentType 取得した Content-Type を格納
 * @param encoding 取得したエンコード指定を格納
 */
void
HttpConnection::parseContentType(const TCHAR *buf, size_t length, tstring &contentType, tstring &encoding)
{
	// 頭のスペースを読み飛ばす
	while (_istspace(*buf)) {
		buf++;
		length--;
	}
	size_t n = 0;
	const TCHAR *p;
	if ((p = _tcschr(buf, ';'))) {
		size_t l = p - buf;
		while (n < l && !_istspace(buf[n])) {
			n++;
		}
		contentType = tstring(buf, n);
		n = l+1;
		while (_istspace(buf[n])) n++;
		if (_tcsnicmp(buf+n, _T("charset"), 7) == 0) {
			n += 7;
			while (_istspace(buf[n])) n++;
			if (buf[n] == '=') {
				n++;
				while (_istspace(buf[n])) n++;
				int l = 0;
				while (n+l < length && buf[n+l] && !_istspace(buf[n+l])) l++;
				encoding = tstring(buf+n, l);
			}
		}
	} else {
		while (n < length && buf[n] && !_istspace(buf[n])) {
			n++;
		}
		contentType = tstring(buf, n);
	}
}


void
HttpConnection::addHeader(const TCHAR *name, const TCHAR *value)
{
	if (_tcsicmp(name, _T("Content-Type")) == 0) {
		parseContentType(value, _tcslen(value), requestContentType, requestEncoding);
	} else if (_tcsicmp(name, _T("Content-Length")) == 0) {
		requestContentLength = _tcstol(value, NULL, 10);
	}
	tstring n = name;
	n += _T(":");
	n += value;
	header.push_back(n);
}
