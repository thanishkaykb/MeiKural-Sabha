//---------------------------------------------------------------------
//
// QR Code Generator for JavaScript
//
// Copyright (c) 2009 Kazuhiko Arase
//
// URL: http://www.d-project.com/
//
// Licensed under the MIT license:
//  http://www.opensource.org/licenses/mit-license.php
//
// The word 'QR Code' is registered trademark of
// DENSO WAVE INCORPORATED
//  http://www.denso-wave.com/qrcode/faqpatent-e.html
//
//---------------------------------------------------------------------

var qrcode = function() {

  //---------------------------------------------------------------------
  // qrcode
  //---------------------------------------------------------------------

  /**
   * qrcode
   * @param typeNumber 1 to 40
   * @param errorCorrectionLevel 'L','M','Q','H'
   */
  var qrcode = function(typeNumber, errorCorrectionLevel) {

    var PAD0 = 0xEC;
    var PAD1 = 0x11;

    var _typeNumber = typeNumber;
    var _errorCorrectionLevel = QRErrorCorrectionLevel[errorCorrectionLevel];
    var _modules = null;
    var _moduleCount = 0;
    var _dataCache = null;
    var _dataList = [];

    var _this = {};

    var makeImpl = function(test, maskPattern) {

      _moduleCount = _typeNumber * 4 + 17;
      _modules = function(moduleCount) {
        var modules = new Array(moduleCount);
        for (var row = 0; row < moduleCount; row += 1) {
          modules[row] = new Array(moduleCount);
          for (var col = 0; col < moduleCount; col += 1) {
            modules[row][col] = null;
          }
        }
        return modules;
      }(_moduleCount);

      setupPositionProbePattern(0, 0);
      setupPositionProbePattern(_moduleCount - 7, 0);
      setupPositionProbePattern(0, _moduleCount - 7);
      setupPositionAdjustPattern();
      setupTimingPattern();
      setupTypeInfo(test, maskPattern);

      if (_typeNumber >= 7) {
        setupTypeNumber(test);
      }

      if (_dataCache == null) {
        _dataCache = createData(_typeNumber, _errorCorrectionLevel, _dataList);
      }

      mapData(_dataCache, maskPattern);
    };

    var setupPositionProbePattern = function(row, col) {

      for (var r = -1; r <= 7; r += 1) {

        if (row + r <= -1 || _moduleCount <= row + r) continue;

        for (var c = -1; c <= 7; c += 1) {

          if (col + c <= -1 || _moduleCount <= col + c) continue;

          if ( (0 <= r && r <= 6 && (c == 0 || c == 6) )
              || (0 <= c && c <= 6 && (r == 0 || r == 6) )
              || (2 <= r && r <= 4 && 2 <= c && c <= 4) ) {
            _modules[row + r][col + c] = true;
          } else {
            _modules[row + r][col + c] = false;
          }
        }
      }
    };

    var getBestMaskPattern = function() {

      var minLostPoint = 0;
      var pattern = 0;

      for (var i = 0; i < 8; i += 1) {

        makeImpl(true, i);

        var lostPoint = QRUtil.getLostPoint(_this);

        if (i == 0 || minLostPoint > lostPoint) {
          minLostPoint = lostPoint;
          pattern = i;
        }
      }

      return pattern;
    };

    var setupTimingPattern = function() {

      for (var r = 8; r < _moduleCount - 8; r += 1) {
        if (_modules[r][6] != null) {
          continue;
        }
        _modules[r][6] = (r % 2 == 0);
      }

      for (var c = 8; c < _moduleCount - 8; c += 1) {
        if (_modules[6][c] != null) {
          continue;
        }
        _modules[6][c] = (c % 2 == 0);
      }
    };

    var setupPositionAdjustPattern = function() {

      var pos = QRUtil.getPatternPosition(_typeNumber);

      for (var i = 0; i < pos.length; i += 1) {

        for (var j = 0; j < pos.length; j += 1) {

          var row = pos[i];
          var col = pos[j];

          if (_modules[row][col] != null) {
            continue;
          }

          for (var r = -2; r <= 2; r += 1) {

            for (var c = -2; c <= 2; c += 1) {

              if (r == -2 || r == 2 || c == -2 || c == 2
                  || (r == 0 && c == 0) ) {
                _modules[row + r][col + c] = true;
              } else {
                _modules[row + r][col + c] = false;
              }
            }
          }
        }
      }
    };

    var setupTypeNumber = function(test) {

      var bits = QRUtil.getBCHTypeNumber(_typeNumber);

      for (var i = 0; i < 18; i += 1) {
        var mod = (!test && ( (bits >> i) & 1) == 1);
        _modules[Math.floor(i / 3)][i % 3 + _moduleCount - 8 - 3] = mod;
      }

      for (var i = 0; i < 18; i += 1) {
        var mod = (!test && ( (bits >> i) & 1) == 1);
        _modules[i % 3 + _moduleCount - 8 - 3][Math.floor(i / 3)] = mod;
      }
    };

    var setupTypeInfo = function(test, maskPattern) {

      var data = (_errorCorrectionLevel << 3) | maskPattern;
      var bits = QRUtil.getBCHTypeInfo(data);

      // vertical
      for (var i = 0; i < 15; i += 1) {

        var mod = (!test && ( (bits >> i) & 1) == 1);

        if (i < 6) {
          _modules[i][8] = mod;
        } else if (i < 8) {
          _modules[i + 1][8] = mod;
        } else {
          _modules[_moduleCount - 15 + i][8] = mod;
        }
      }

      // horizontal
      for (var i = 0; i < 15; i += 1) {

        var mod = (!test && ( (bits >> i) & 1) == 1);

        if (i < 8) {
          _modules[8][_moduleCount - i - 1] = mod;
        } else if (i < 9) {
          _modules[8][15 - i - 1 + 1] = mod;
        } else {
          _modules[8][15 - i - 1] = mod;
        }
      }

      // fixed module
      _modules[_moduleCount - 8][8] = (!test);
    };

    var mapData = function(data, maskPattern) {

      var inc = -1;
      var row = _moduleCount - 1;
      var bitIndex = 7;
      var byteIndex = 0;
      var maskFunc = QRUtil.getMaskFunction(maskPattern);

      for (var col = _moduleCount - 1; col > 0; col -= 2) {

        if (col == 6) col -= 1;

        while (true) {

          for (var c = 0; c < 2; c += 1) {

            if (_modules[row][col - c] == null) {

              var dark = false;

              if (byteIndex < data.length) {
                dark = ( ( (data[byteIndex] >>> bitIndex) & 1) == 1);
              }

              var mask = maskFunc(row, col - c);

              if (mask) {
                dark = !dark;
              }

              _modules[row][col - c] = dark;
              bitIndex -= 1;

              if (bitIndex == -1) {
                byteIndex += 1;
                bitIndex = 7;
              }
            }
          }

          row += inc;

          if (row < 0 || _moduleCount <= row) {
            row -= inc;
            inc = -inc;
            break;
          }
        }
      }
    };

    var createBytes = function(buffer, rsBlocks) {

      var offset = 0;

      var maxDcCount = 0;
      var maxEcCount = 0;

      var dcdata = new Array(rsBlocks.length);
      var ecdata = new Array(rsBlocks.length);

      for (var r = 0; r < rsBlocks.length; r += 1) {

        var dcCount = rsBlocks[r].dataCount;
        var ecCount = rsBlocks[r].totalCount - dcCount;

        maxDcCount = Math.max(maxDcCount, dcCount);
        maxEcCount = Math.max(maxEcCount, ecCount);

        dcdata[r] = new Array(dcCount);

        for (var i = 0; i < dcdata[r].length; i += 1) {
          dcdata[r][i] = 0xff & buffer.getBuffer()[i + offset];
        }
        offset += dcCount;

        var rsPoly = QRUtil.getErrorCorrectPolynomial(ecCount);
        var rawPoly = qrPolynomial(dcdata[r], rsPoly.getLength() - 1);

        var modPoly = rawPoly.mod(rsPoly);
        ecdata[r] = new Array(rsPoly.getLength() - 1);
        for (var i = 0; i < ecdata[r].length; i += 1) {
          var modIndex = i + modPoly.getLength() - ecdata[r].length;
          ecdata[r][i] = (modIndex >= 0)? modPoly.getAt(modIndex) : 0;
        }
      }

      var totalCodeCount = 0;
      for (var i = 0; i < rsBlocks.length; i += 1) {
        totalCodeCount += rsBlocks[i].totalCount;
      }

      var data = new Array(totalCodeCount);
      var index = 0;

      for (var i = 0; i < maxDcCount; i += 1) {
        for (var r = 0; r < rsBlocks.length; r += 1) {
          if (i < dcdata[r].length) {
            data[index] = dcdata[r][i];
            index += 1;
          }
        }
      }

      for (var i = 0; i < maxEcCount; i += 1) {
        for (var r = 0; r < rsBlocks.length; r += 1) {
          if (i < ecdata[r].length) {
            data[index] = ecdata[r][i];
            index += 1;
          }
        }
      }

      return data;
    };

    var createData = function(typeNumber, errorCorrectionLevel, dataList) {

      var rsBlocks = QRRSBlock.getRSBlocks(typeNumber, errorCorrectionLevel);

      var buffer = qrBitBuffer();

      for (var i = 0; i < dataList.length; i += 1) {
        var data = dataList[i];
        buffer.put(data.getMode(), 4);
        buffer.put(data.getLength(), QRUtil.getLengthInBits(data.getMode(), typeNumber) );
        data.write(buffer);
      }

      // calc num max data.
      var totalDataCount = 0;
      for (var i = 0; i < rsBlocks.length; i += 1) {
        totalDataCount += rsBlocks[i].dataCount;
      }

      if (buffer.getLengthInBits() > totalDataCount * 8) {
        throw 'code length overflow. ('
          + buffer.getLengthInBits()
          + '>'
          + totalDataCount * 8
          + ')';
      }

      // end code
      if (buffer.getLengthInBits() + 4 <= totalDataCount * 8) {
        buffer.put(0, 4);
      }

      // padding
      while (buffer.getLengthInBits() % 8 != 0) {
        buffer.putBit(false);
      }

      // padding
      while (true) {

        if (buffer.getLengthInBits() >= totalDataCount * 8) {
          break;
        }
        buffer.put(PAD0, 8);

        if (buffer.getLengthInBits() >= totalDataCount * 8) {
          break;
        }
        buffer.put(PAD1, 8);
      }

      return createBytes(buffer, rsBlocks);
    };

    _this.addData = function(data, mode) {

      mode = mode || 'Byte';

      var newData = null;

      switch(mode) {
      case 'Numeric' :
        newData = qrNumber(data);
        break;
      case 'Alphanumeric' :
        newData = qrAlphaNum(data);
        break;
      case 'Byte' :
        newData = qr8BitByte(data);
        break;
      case 'Kanji' :
        newData = qrKanji(data);
        break;
      default :
        throw 'mode:' + mode;
      }

      _dataList.push(newData);
      _dataCache = null;
    };

    _this.isDark = function(row, col) {
      if (row < 0 || _moduleCount <= row || col < 0 || _moduleCount <= col) {
        throw row + ',' + col;
      }
      return _modules[row][col];
    };

    _this.getModuleCount = function() {
      return _moduleCount;
    };

    _this.make = function() {
      if (_typeNumber < 1) {
        var typeNumber = 1;

        for (; typeNumber < 40; typeNumber++) {
          var rsBlocks = QRRSBlock.getRSBlocks(typeNumber, _errorCorrectionLevel);
          var buffer = qrBitBuffer();

          for (var i = 0; i < _dataList.length; i++) {
            var data = _dataList[i];
            buffer.put(data.getMode(), 4);
            buffer.put(data.getLength(), QRUtil.getLengthInBits(data.getMode(), typeNumber) );
            data.write(buffer);
          }

          var totalDataCount = 0;
          for (var i = 0; i < rsBlocks.length; i++) {
            totalDataCount += rsBlocks[i].dataCount;
          }

          if (buffer.getLengthInBits() <= totalDataCount * 8) {
            break;
          }
        }

        _typeNumber = typeNumber;
      }

      makeImpl(false, getBestMaskPattern() );
    };

    _this.createTableTag = function(cellSize, margin) {

      cellSize = cellSize || 2;
      margin = (typeof margin == 'undefined')? cellSize * 4 : margin;

      var qrHtml = '';

      qrHtml += '<table style="';
      qrHtml += ' border-width: 0px; border-style: none;';
      qrHtml += ' border-collapse: collapse;';
      qrHtml += ' padding: 0px; margin: ' + margin + 'px;';
      qrHtml += '">';
      qrHtml += '<tbody>';

      for (var r = 0; r < _this.getModuleCount(); r += 1) {

        qrHtml += '<tr>';

        for (var c = 0; c < _this.getModuleCount(); c += 1) {
          qrHtml += '<td style="';
          qrHtml += ' border-width: 0px; border-style: none;';
          qrHtml += ' border-collapse: collapse;';
          qrHtml += ' padding: 0px; margin: 0px;';
          qrHtml += ' width: ' + cellSize + 'px;';
          qrHtml += ' height: ' + cellSize + 'px;';
          qrHtml += ' background-color: ';
          qrHtml += _this.isDark(r, c)? '#000000' : '#ffffff';
          qrHtml += ';';
          qrHtml += '"/>';
        }

        qrHtml += '</tr>';
      }

      qrHtml += '</tbody>';
      qrHtml += '</table>';

      return qrHtml;
    };

    _this.createSvgTag = function(cellSize, margin, alt, title) {

      var opts = {};
      if (typeof arguments[0] == 'object') {
        // Called by options.
        opts = arguments[0];
        // overwrite cellSize and margin.
        cellSize = opts.cellSize;
        margin = opts.margin;
        alt = opts.alt;
        title = opts.title;
      }

      cellSize = cellSize || 2;
      margin = (typeof margin == 'undefined')? cellSize * 4 : margin;

      // Compose alt property surrogate
      alt = (typeof alt === 'string') ? {text: alt} : alt || {};
      alt.text = alt.text || null;
      alt.id = (alt.text) ? alt.id || 'qrcode-description' : null;

      // Compose title property surrogate
      title = (typeof title === 'string') ? {text: title} : title || {};
      title.text = title.text || null;
      title.id = (title.text) ? title.id || 'qrcode-title' : null;

      var size = _this.getModuleCount() * cellSize + margin * 2;
      var c, mc, r, mr, qrSvg='', rect;

      rect = 'l' + cellSize + ',0 0,' + cellSize +
        ' -' + cellSize + ',0 0,-' + cellSize + 'z ';

      qrSvg += '<svg version="1.1" xmlns="http://www.w3.org/2000/svg"';
      qrSvg += !opts.scalable ? ' width="' + size + 'px" height="' + size + 'px"' : '';
      qrSvg += ' viewBox="0 0 ' + size + ' ' + size + '" ';
      qrSvg += ' preserveAspectRatio="xMinYMin meet"';
      qrSvg += (title.text || alt.text) ? ' role="img" aria-labelledby="' +
          escapeXml([title.id, alt.id].join(' ').trim() ) + '"' : '';
      qrSvg += '>';
      qrSvg += (title.text) ? '<title id="' + escapeXml(title.id) + '">' +
          escapeXml(title.text) + '</title>' : '';
      qrSvg += (alt.text) ? '<description id="' + escapeXml(alt.id) + '">' +
          escapeXml(alt.text) + '</description>' : '';
      qrSvg += '<rect width="100%" height="100%" fill="white" cx="0" cy="0"/>';
      qrSvg += '<path d="';

      for (r = 0; r < _this.getModuleCount(); r += 1) {
        mr = r * cellSize + margin;
        for (c = 0; c < _this.getModuleCount(); c += 1) {
          if (_this.isDark(r, c) ) {
            mc = c*cellSize+margin;
            qrSvg += 'M' + mc + ',' + mr + rect;
          }
        }
      }

      qrSvg += '" stroke="transparent" fill="black"/>';
      qrSvg += '</svg>';

      return qrSvg;
    };

    _this.createDataURL = function(cellSize, margin) {

      cellSize = cellSize || 2;
      margin = (typeof margin == 'undefined')? cellSize * 4 : margin;

      var size = _this.getModuleCount() * cellSize + margin * 2;
      var min = margin;
      var max = size - margin;

      return createDataURL(size, size, function(x, y) {
        if (min <= x && x < max && min <= y && y < max) {
          var c = Math.floor( (x - min) / cellSize);
          var r = Math.floor( (y - min) / cellSize);
          return _this.isDark(r, c)? 0 : 1;
        } else {
          return 1;
        }
      } );
    };

    _this.createImgTag = function(cellSize, margin, alt) {

      cellSize = cellSize || 2;
      margin = (typeof margin == 'undefined')? cellSize * 4 : margin;

      var size = _this.getModuleCount() * cellSize + margin * 2;

      var img = '';
      img += '<img';
      img += '\u0020src="';
      img += _this.createDataURL(cellSize, margin);
      img += '"';
      img += '\u0020width="';
      img += size;
      img += '"';
      img += '\u0020height="';
      img += size;
      img += '"';
      if (alt) {
        img += '\u0020alt="';
        img += escapeXml(alt);
        img += '"';
      }
      img += '/>';

      return img;
    };

    var escapeXml = function(s) {
      var escaped = '';
      for (var i = 0; i < s.length; i += 1) {
        var c = s.charAt(i);
        switch(c) {
        case '<': escaped += '&lt;'; break;
        case '>': escaped += '&gt;'; break;
        case '&': escaped += '&amp;'; break;
        case '"': escaped += '&quot;'; break;
        default : escaped += c; break;
        }
      }
      return escaped;
    };

    var _createHalfASCII = function(margin) {
      var cellSize = 1;
      margin = (typeof margin == 'undefined')? cellSize * 2 : margin;

      var size = _this.getModuleCount() * cellSize + margin * 2;
      var min = margin;
      var max = size - margin;

      var y, x, r1, r2, p;

      var blocks = {
        '██': '█',
        '█ ': '▀',
        ' █': '▄',
        '  ': ' '
      };

      var blocksLastLineNoMargin = {
        '██': '▀',
        '█ ': '▀',
        ' █': ' ',
        '  ': ' '
      };

      var ascii = '';
      for (y = 0; y < size; y += 2) {
        r1 = Math.floor((y - min) / cellSize);
        r2 = Math.floor((y + 1 - min) / cellSize);
        for (x = 0; x < size; x += 1) {
          p = '█';

          if (min <= x && x < max && min <= y && y < max && _this.isDark(r1, Math.floor((x - min) / cellSize))) {
            p = ' ';
          }

          if (min <= x && x < max && min <= y+1 && y+1 < max && _this.isDark(r2, Math.floor((x - min) / cellSize))) {
            p += ' ';
          }
          else {
            p += '█';
          }

          // Output 2 characters per pixel, to create full square. 1 character per pixels gives only half width of square.
          ascii += (margin < 1 && y+1 >= max) ? blocksLastLineNoMargin[p] : blocks[p];
        }

        ascii += '\n';
      }

      if (size % 2 && margin > 0) {
        return ascii.substring(0, ascii.length - size - 1) + Array(size+1).join('▀');
      }

      return ascii.substring(0, ascii.length-1);
    };

    _this.createASCII = function(cellSize, margin) {
      cellSize = cellSize || 1;

      if (cellSize < 2) {
        return _createHalfASCII(margin);
      }

      cellSize -= 1;
      margin = (typeof margin == 'undefined')? cellSize * 2 : margin;

      var size = _this.getModuleCount() * cellSize + margin * 2;
      var min = margin;
      var max = size - margin;

      var y, x, r, p;

      var white = Array(cellSize+1).join('██');
      var black = Array(cellSize+1).join('  ');

      var ascii = '';
      var line = '';
      for (y = 0; y < size; y += 1) {
        r = Math.floor( (y - min) / cellSize);
        line = '';
        for (x = 0; x < size; x += 1) {
          p = 1;

          if (min <= x && x < max && min <= y && y < max && _this.isDark(r, Math.floor((x - min) / cellSize))) {
            p = 0;
          }

          // Output 2 characters per pixel, to create full square. 1 character per pixels gives only half width of square.
          line += p ? white : black;
        }

        for (r = 0; r < cellSize; r += 1) {
          ascii += line + '\n';
        }
      }

      return ascii.substring(0, ascii.length-1);
    };

    _this.renderTo2dContext = function(context, cellSize) {
      cellSize = cellSize || 2;
      var length = _this.getModuleCount();
      for (var row = 0; row < length; row++) {
        for (var col = 0; col < length; col++) {
          context.fillStyle = _this.isDark(row, col) ? 'black' : 'white';
          context.fillRect(row * cellSize, col * cellSize, cellSize, cellSize);
        }
      }
    }

    return _this;
  };

  //---------------------------------------------------------------------
  // qrcode.stringToBytes
  //---------------------------------------------------------------------

  qrcode.stringToBytesFuncs = {
    'default' : function(s) {
      var bytes = [];
      for (var i = 0; i < s.length; i += 1) {
        var c = s.charCodeAt(i);
        bytes.push(c & 0xff);
      }
      return bytes;
    }
  };

  qrcode.stringToBytes = qrcode.stringToBytesFuncs['default'];

  //---------------------------------------------------------------------
  // qrcode.createStringToBytes
  //---------------------------------------------------------------------

  /**
   * @param unicodeData base64 string of byte array.
   * [16bit Unicode],[16bit Bytes], ...
   * @param numChars
   */
  qrcode.createStringToBytes = function(unicodeData, numChars) {

    // create conversion map.

    var unicodeMap = function() {

      var bin = base64DecodeInputStream(unicodeData);
      var read = function() {
        var b = bin.read();
        if (b == -1) throw 'eof';
        return b;
      };

      var count = 0;
      var unicodeMap = {};
      while (true) {
        var b0 = bin.read();
        if (b0 == -1) break;
        var b1 = read();
        var b2 = read();
        var b3 = read();
        var k = String.fromCharCode( (b0 << 8) | b1);
        var v = (b2 << 8) | b3;
        unicodeMap[k] = v;
        count += 1;
      }
      if (count != numChars) {
        throw count + ' != ' + numChars;
      }

      return unicodeMap;
    }();

    var unknownChar = '?'.charCodeAt(0);

    return function(s) {
      var bytes = [];
      for (var i = 0; i < s.length; i += 1) {
        var c = s.charCodeAt(i);
        if (c < 128) {
          bytes.push(c);
        } else {
          var b = unicodeMap[s.charAt(i)];
          if (typeof b == 'number') {
            if ( (b & 0xff) == b) {
              // 1byte
              bytes.push(b);
            } else {
              // 2bytes
              bytes.push(b >>> 8);
              bytes.push(b & 0xff);
            }
          } else {
            bytes.push(unknownChar);
          }
        }
      }
      return bytes;
    };
  };

  //---------------------------------------------------------------------
  // QRMode
  //---------------------------------------------------------------------

  var QRMode = {
    MODE_NUMBER :    1 << 0,
    MODE_ALPHA_NUM : 1 << 1,
    MODE_8BIT_BYTE : 1 << 2,
    MODE_KANJI :     1 << 3
  };

  //---------------------------------------------------------------------
  // QRErrorCorrectionLevel
  //---------------------------------------------------------------------

  var QRErrorCorrectionLevel = {
    L : 1,
    M : 0,
    Q : 3,
    H : 2
  };

  //---------------------------------------------------------------------
  // QRMaskPattern
  //---------------------------------------------------------------------

  var QRMaskPattern = {
    PATTERN000 : 0,
    PATTERN001 : 1,
    PATTERN010 : 2,
    PATTERN011 : 3,
    PATTERN100 : 4,
    PATTERN101 : 5,
    PATTERN110 : 6,
    PATTERN111 : 7
  };

  //---------------------------------------------------------------------
  // QRUtil
  //---------------------------------------------------------------------

  var QRUtil = function() {

    var PATTERN_POSITION_TABLE = [
      [],
      [6, 18],
      [6, 22],
      [6, 26],
      [6, 30],
      [6, 34],
      [6, 22, 38],
      [6, 24, 42],
      [6, 26, 46],
      [6, 28, 50],
      [6, 30, 54],
      [6, 32, 58],
      [6, 34, 62],
      [6, 26, 46, 66],
      [6, 26, 48, 70],
      [6, 26, 50, 74],
      [6, 30, 54, 78],
      [6, 30, 56, 82],
      [6, 30, 58, 86],
      [6, 34, 62, 90],
      [6, 28, 50, 72, 94],
      [6, 26, 50, 74, 98],
      [6, 30, 54, 78, 102],
      [6, 28, 54, 80, 106],
      [6, 32, 58, 84, 110],
      [6, 30, 58, 86, 114],
      [6, 34, 62, 90, 118],
      [6, 26, 50, 74, 98, 122],
      [6, 30, 54, 78, 102, 126],
      [6, 26, 52, 78, 104, 130],
      [6, 30, 56, 82, 108, 134],
      [6, 34, 60, 86, 112, 138],
      [6, 30, 58, 86, 114, 142],
      [6, 34, 62, 90, 118, 146],
      [6, 30, 54, 78, 102, 126, 150],
      [6, 24, 50, 76, 102, 128, 154],
      [6, 28, 54, 80, 106, 132, 158],
      [6, 32, 58, 84, 110, 136, 162],
      [6, 26, 54, 82, 110, 138, 166],
      [6, 30, 58, 86, 114, 142, 170]
    ];
    var G15 = (1 << 10) | (1 << 8) | (1 << 5) | (1 << 4) | (1 << 2) | (1 << 1) | (1 << 0);
    var G18 = (1 << 12) | (1 << 11) | (1 << 10) | (1 << 9) | (1 << 8) | (1 << 5) | (1 << 2) | (1 << 0);
    var G15_MASK = (1 << 14) | (1 << 12) | (1 << 10) | (1 << 4) | (1 << 1);

    var _this = {};

    var getBCHDigit = function(data) {
      var digit = 0;
      while (data != 0) {
        digit += 1;
        data >>>= 1;
      }
      return digit;
    };

    _this.getBCHTypeInfo = function(data) {
      var d = data << 10;
      while (getBCHDigit(d) - getBCHDigit(G15) >= 0) {
        d ^= (G15 << (getBCHDigit(d) - getBCHDigit(G15) ) );
      }
      return ( (data << 10) | d) ^ G15_MASK;
    };

    _this.getBCHTypeNumber = function(data) {
      var d = data << 12;
      while (getBCHDigit(d) - getBCHDigit(G18) >= 0) {
        d ^= (G18 << (getBCHDigit(d) - getBCHDigit(G18) ) );
      }
      return (data << 12) | d;
    };

    _this.getPatternPosition = function(typeNumber) {
      return PATTERN_POSITION_TABLE[typeNumber - 1];
    };

    _this.getMaskFunction = function(maskPattern) {

      switch (maskPattern) {

      case QRMaskPattern.PATTERN000 :
        return function(i, j) { return (i + j) % 2 == 0; };
      case QRMaskPattern.PATTERN001 :
        return function(i, j) { return i % 2 == 0; };
      case QRMaskPattern.PATTERN010 :
        return function(i, j) { return j % 3 == 0; };
      case QRMaskPattern.PATTERN011 :
        return function(i, j) { return (i + j) % 3 == 0; };
      case QRMaskPattern.PATTERN100 :
        return function(i, j) { return (Math.floor(i / 2) + Math.floor(j / 3) ) % 2 == 0; };
      case QRMaskPattern.PATTERN101 :
        return function(i, j) { return (i * j) % 2 + (i * j) % 3 == 0; };
      case QRMaskPattern.PATTERN110 :
        return function(i, j) { return ( (i * j) % 2 + (i * j) % 3) % 2 == 0; };
      case QRMaskPattern.PATTERN111 :
        return function(i, j) { return ( (i * j) % 3 + (i + j) % 2) % 2 == 0; };

      default :
        throw 'bad maskPattern:' + maskPattern;
      }
    };

    _this.getErrorCorrectPolynomial = function(errorCorrectLength) {
      var a = qrPolynomial([1], 0);
      for (var i = 0; i < errorCorrectLength; i += 1) {
        a = a.multiply(qrPolynomial([1, QRMath.gexp(i)], 0) );
      }
      return a;
    };

    _this.getLengthInBits = function(mode, type) {

      if (1 <= type && type < 10) {

        // 1 - 9

        switch(mode) {
        case QRMode.MODE_NUMBER    : return 10;
        case QRMode.MODE_ALPHA_NUM : return 9;
        case QRMode.MODE_8BIT_BYTE : return 8;
        case QRMode.MODE_KANJI     : return 8;
        default :
          throw 'mode:' + mode;
        }

      } else if (type < 27) {

        // 10 - 26

        switch(mode) {
        case QRMode.MODE_NUMBER    : return 12;
        case QRMode.MODE_ALPHA_NUM : return 11;
        case QRMode.MODE_8BIT_BYTE : return 16;
        case QRMode.MODE_KANJI     : return 10;
        default :
          throw 'mode:' + mode;
        }

      } else if (type < 41) {

        // 27 - 40

        switch(mode) {
        case QRMode.MODE_NUMBER    : return 14;
        case QRMode.MODE_ALPHA_NUM : return 13;
        case QRMode.MODE_8BIT_BYTE : return 16;
        case QRMode.MODE_KANJI     : return 12;
        default :
          throw 'mode:' + mode;
        }

      } else {
        throw 'type:' + type;
      }
    };

    _this.getLostPoint = function(qrcode) {

      var moduleCount = qrcode.getModuleCount();

      var lostPoint = 0;

      // LEVEL1

      for (var row = 0; row < moduleCount; row += 1) {
        for (var col = 0; col < moduleCount; col += 1) {

          var sameCount = 0;
          var dark = qrcode.isDark(row, col);

          for (var r = -1; r <= 1; r += 1) {

            if (row + r < 0 || moduleCount <= row + r) {
              continue;
            }

            for (var c = -1; c <= 1; c += 1) {

              if (col + c < 0 || moduleCount <= col + c) {
                continue;
              }

              if (r == 0 && c == 0) {
                continue;
              }

              if (dark == qrcode.isDark(row + r, col + c) ) {
                sameCount += 1;
              }
            }
          }

          if (sameCount > 5) {
            lostPoint += (3 + sameCount - 5);
          }
        }
      };

      // LEVEL2

      for (var row = 0; row < moduleCount - 1; row += 1) {
        for (var col = 0; col < moduleCount - 1; col += 1) {
          var count = 0;
          if (qrcode.isDark(row, col) ) count += 1;
          if (qrcode.isDark(row + 1, col) ) count += 1;
          if (qrcode.isDark(row, col + 1) ) count += 1;
          if (qrcode.isDark(row + 1, col + 1) ) count += 1;
          if (count == 0 || count == 4) {
            lostPoint += 3;
          }
        }
      }

      // LEVEL3

      for (var row = 0; row < moduleCount; row += 1) {
        for (var col = 0; col < moduleCount - 6; col += 1) {
          if (qrcode.isDark(row, col)
              && !qrcode.isDark(row, col + 1)
              &&  qrcode.isDark(row, col + 2)
              &&  qrcode.isDark(row, col + 3)
              &&  qrcode.isDark(row, col + 4)
              && !qrcode.isDark(row, col + 5)
              &&  qrcode.isDark(row, col + 6) ) {
            lostPoint += 40;
          }
        }
      }

      for (var col = 0; col < moduleCount; col += 1) {
        for (var row = 0; row < moduleCount - 6; row += 1) {
          if (qrcode.isDark(row, col)
              && !qrcode.isDark(row + 1, col)
              &&  qrcode.isDark(row + 2, col)
              &&  qrcode.isDark(row + 3, col)
              &&  qrcode.isDark(row + 4, col)
              && !qrcode.isDark(row + 5, col)
              &&  qrcode.isDark(row + 6, col) ) {
            lostPoint += 40;
          }
        }
      }

      // LEVEL4

      var darkCount = 0;

      for (var col = 0; col < moduleCount; col += 1) {
        for (var row = 0; row < moduleCount; row += 1) {
          if (qrcode.isDark(row, col) ) {
            darkCount += 1;
          }
        }
      }

      var ratio = Math.abs(100 * darkCount / moduleCount / moduleCount - 50) / 5;
      lostPoint += ratio * 10;

      return lostPoint;
    };

    return _this;
  }();

  //---------------------------------------------------------------------
  // QRMath
  //---------------------------------------------------------------------

  var QRMath = function() {

    var EXP_TABLE = new Array(256);
    var LOG_TABLE = new Array(256);

    // initialize tables
    for (var i = 0; i < 8; i += 1) {
      EXP_TABLE[i] = 1 << i;
    }
    for (var i = 8; i < 256; i += 1) {
      EXP_TABLE[i] = EXP_TABLE[i - 4]
        ^ EXP_TABLE[i - 5]
        ^ EXP_TABLE[i - 6]
        ^ EXP_TABLE[i - 8];
    }
    for (var i = 0; i < 255; i += 1) {
      LOG_TABLE[EXP_TABLE[i] ] = i;
    }

    var _this = {};

    _this.glog = function(n) {

      if (n < 1) {
        throw 'glog(' + n + ')';
      }

      return LOG_TABLE[n];
    };

    _this.gexp = function(n) {

      while (n < 0) {
        n += 255;
      }

      while (n >= 256) {
        n -= 255;
      }

      return EXP_TABLE[n];
    };

    return _this;
  }();

  //---------------------------------------------------------------------
  // qrPolynomial
  //---------------------------------------------------------------------

  function qrPolynomial(num, shift) {

    if (typeof num.length == 'undefined') {
      throw num.length + '/' + shift;
    }

    var _num = function() {
      var offset = 0;
      while (offset < num.length && num[offset] == 0) {
        offset += 1;
      }
      var _num = new Array(num.length - offset + shift);
      for (var i = 0; i < num.length - offset; i += 1) {
        _num[i] = num[i + offset];
      }
      return _num;
    }();

    var _this = {};

    _this.getAt = function(index) {
      return _num[index];
    };

    _this.getLength = function() {
      return _num.length;
    };

    _this.multiply = function(e) {

      var num = new Array(_this.getLength() + e.getLength() - 1);

      for (var i = 0; i < _this.getLength(); i += 1) {
        for (var j = 0; j < e.getLength(); j += 1) {
          num[i + j] ^= QRMath.gexp(QRMath.glog(_this.getAt(i) ) + QRMath.glog(e.getAt(j) ) );
        }
      }

      return qrPolynomial(num, 0);
    };

    _this.mod = function(e) {

      if (_this.getLength() - e.getLength() < 0) {
        return _this;
      }

      var ratio = QRMath.glog(_this.getAt(0) ) - QRMath.glog(e.getAt(0) );

      var num = new Array(_this.getLength() );
      for (var i = 0; i < _this.getLength(); i += 1) {
        num[i] = _this.getAt(i);
      }

      for (var i = 0; i < e.getLength(); i += 1) {
        num[i] ^= QRMath.gexp(QRMath.glog(e.getAt(i) ) + ratio);
      }

      // recursive call
      return qrPolynomial(num, 0).mod(e);
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // QRRSBlock
  //---------------------------------------------------------------------

  var QRRSBlock = function() {

    var RS_BLOCK_TABLE = [

      // L
      // M
      // Q
      // H

      // 1
      [1, 26, 19],
      [1, 26, 16],
      [1, 26, 13],
      [1, 26, 9],

      // 2
      [1, 44, 34],
      [1, 44, 28],
      [1, 44, 22],
      [1, 44, 16],

      // 3
      [1, 70, 55],
      [1, 70, 44],
      [2, 35, 17],
      [2, 35, 13],

      // 4
      [1, 100, 80],
      [2, 50, 32],
      [2, 50, 24],
      [4, 25, 9],

      // 5
      [1, 134, 108],
      [2, 67, 43],
      [2, 33, 15, 2, 34, 16],
      [2, 33, 11, 2, 34, 12],

      // 6
      [2, 86, 68],
      [4, 43, 27],
      [4, 43, 19],
      [4, 43, 15],

      // 7
      [2, 98, 78],
      [4, 49, 31],
      [2, 32, 14, 4, 33, 15],
      [4, 39, 13, 1, 40, 14],

      // 8
      [2, 121, 97],
      [2, 60, 38, 2, 61, 39],
      [4, 40, 18, 2, 41, 19],
      [4, 40, 14, 2, 41, 15],

      // 9
      [2, 146, 116],
      [3, 58, 36, 2, 59, 37],
      [4, 36, 16, 4, 37, 17],
      [4, 36, 12, 4, 37, 13],

      // 10
      [2, 86, 68, 2, 87, 69],
      [4, 69, 43, 1, 70, 44],
      [6, 43, 19, 2, 44, 20],
      [6, 43, 15, 2, 44, 16],

      // 11
      [4, 101, 81],
      [1, 80, 50, 4, 81, 51],
      [4, 50, 22, 4, 51, 23],
      [3, 36, 12, 8, 37, 13],

      // 12
      [2, 116, 92, 2, 117, 93],
      [6, 58, 36, 2, 59, 37],
      [4, 46, 20, 6, 47, 21],
      [7, 42, 14, 4, 43, 15],

      // 13
      [4, 133, 107],
      [8, 59, 37, 1, 60, 38],
      [8, 44, 20, 4, 45, 21],
      [12, 33, 11, 4, 34, 12],

      // 14
      [3, 145, 115, 1, 146, 116],
      [4, 64, 40, 5, 65, 41],
      [11, 36, 16, 5, 37, 17],
      [11, 36, 12, 5, 37, 13],

      // 15
      [5, 109, 87, 1, 110, 88],
      [5, 65, 41, 5, 66, 42],
      [5, 54, 24, 7, 55, 25],
      [11, 36, 12, 7, 37, 13],

      // 16
      [5, 122, 98, 1, 123, 99],
      [7, 73, 45, 3, 74, 46],
      [15, 43, 19, 2, 44, 20],
      [3, 45, 15, 13, 46, 16],

      // 17
      [1, 135, 107, 5, 136, 108],
      [10, 74, 46, 1, 75, 47],
      [1, 50, 22, 15, 51, 23],
      [2, 42, 14, 17, 43, 15],

      // 18
      [5, 150, 120, 1, 151, 121],
      [9, 69, 43, 4, 70, 44],
      [17, 50, 22, 1, 51, 23],
      [2, 42, 14, 19, 43, 15],

      // 19
      [3, 141, 113, 4, 142, 114],
      [3, 70, 44, 11, 71, 45],
      [17, 47, 21, 4, 48, 22],
      [9, 39, 13, 16, 40, 14],

      // 20
      [3, 135, 107, 5, 136, 108],
      [3, 67, 41, 13, 68, 42],
      [15, 54, 24, 5, 55, 25],
      [15, 43, 15, 10, 44, 16],

      // 21
      [4, 144, 116, 4, 145, 117],
      [17, 68, 42],
      [17, 50, 22, 6, 51, 23],
      [19, 46, 16, 6, 47, 17],

      // 22
      [2, 139, 111, 7, 140, 112],
      [17, 74, 46],
      [7, 54, 24, 16, 55, 25],
      [34, 37, 13],

      // 23
      [4, 151, 121, 5, 152, 122],
      [4, 75, 47, 14, 76, 48],
      [11, 54, 24, 14, 55, 25],
      [16, 45, 15, 14, 46, 16],

      // 24
      [6, 147, 117, 4, 148, 118],
      [6, 73, 45, 14, 74, 46],
      [11, 54, 24, 16, 55, 25],
      [30, 46, 16, 2, 47, 17],

      // 25
      [8, 132, 106, 4, 133, 107],
      [8, 75, 47, 13, 76, 48],
      [7, 54, 24, 22, 55, 25],
      [22, 45, 15, 13, 46, 16],

      // 26
      [10, 142, 114, 2, 143, 115],
      [19, 74, 46, 4, 75, 47],
      [28, 50, 22, 6, 51, 23],
      [33, 46, 16, 4, 47, 17],

      // 27
      [8, 152, 122, 4, 153, 123],
      [22, 73, 45, 3, 74, 46],
      [8, 53, 23, 26, 54, 24],
      [12, 45, 15, 28, 46, 16],

      // 28
      [3, 147, 117, 10, 148, 118],
      [3, 73, 45, 23, 74, 46],
      [4, 54, 24, 31, 55, 25],
      [11, 45, 15, 31, 46, 16],

      // 29
      [7, 146, 116, 7, 147, 117],
      [21, 73, 45, 7, 74, 46],
      [1, 53, 23, 37, 54, 24],
      [19, 45, 15, 26, 46, 16],

      // 30
      [5, 145, 115, 10, 146, 116],
      [19, 75, 47, 10, 76, 48],
      [15, 54, 24, 25, 55, 25],
      [23, 45, 15, 25, 46, 16],

      // 31
      [13, 145, 115, 3, 146, 116],
      [2, 74, 46, 29, 75, 47],
      [42, 54, 24, 1, 55, 25],
      [23, 45, 15, 28, 46, 16],

      // 32
      [17, 145, 115],
      [10, 74, 46, 23, 75, 47],
      [10, 54, 24, 35, 55, 25],
      [19, 45, 15, 35, 46, 16],

      // 33
      [17, 145, 115, 1, 146, 116],
      [14, 74, 46, 21, 75, 47],
      [29, 54, 24, 19, 55, 25],
      [11, 45, 15, 46, 46, 16],

      // 34
      [13, 145, 115, 6, 146, 116],
      [14, 74, 46, 23, 75, 47],
      [44, 54, 24, 7, 55, 25],
      [59, 46, 16, 1, 47, 17],

      // 35
      [12, 151, 121, 7, 152, 122],
      [12, 75, 47, 26, 76, 48],
      [39, 54, 24, 14, 55, 25],
      [22, 45, 15, 41, 46, 16],

      // 36
      [6, 151, 121, 14, 152, 122],
      [6, 75, 47, 34, 76, 48],
      [46, 54, 24, 10, 55, 25],
      [2, 45, 15, 64, 46, 16],

      // 37
      [17, 152, 122, 4, 153, 123],
      [29, 74, 46, 14, 75, 47],
      [49, 54, 24, 10, 55, 25],
      [24, 45, 15, 46, 46, 16],

      // 38
      [4, 152, 122, 18, 153, 123],
      [13, 74, 46, 32, 75, 47],
      [48, 54, 24, 14, 55, 25],
      [42, 45, 15, 32, 46, 16],

      // 39
      [20, 147, 117, 4, 148, 118],
      [40, 75, 47, 7, 76, 48],
      [43, 54, 24, 22, 55, 25],
      [10, 45, 15, 67, 46, 16],

      // 40
      [19, 148, 118, 6, 149, 119],
      [18, 75, 47, 31, 76, 48],
      [34, 54, 24, 34, 55, 25],
      [20, 45, 15, 61, 46, 16]
    ];

    var qrRSBlock = function(totalCount, dataCount) {
      var _this = {};
      _this.totalCount = totalCount;
      _this.dataCount = dataCount;
      return _this;
    };

    var _this = {};

    var getRsBlockTable = function(typeNumber, errorCorrectionLevel) {

      switch(errorCorrectionLevel) {
      case QRErrorCorrectionLevel.L :
        return RS_BLOCK_TABLE[(typeNumber - 1) * 4 + 0];
      case QRErrorCorrectionLevel.M :
        return RS_BLOCK_TABLE[(typeNumber - 1) * 4 + 1];
      case QRErrorCorrectionLevel.Q :
        return RS_BLOCK_TABLE[(typeNumber - 1) * 4 + 2];
      case QRErrorCorrectionLevel.H :
        return RS_BLOCK_TABLE[(typeNumber - 1) * 4 + 3];
      default :
        return undefined;
      }
    };

    _this.getRSBlocks = function(typeNumber, errorCorrectionLevel) {

      var rsBlock = getRsBlockTable(typeNumber, errorCorrectionLevel);

      if (typeof rsBlock == 'undefined') {
        throw 'bad rs block @ typeNumber:' + typeNumber +
            '/errorCorrectionLevel:' + errorCorrectionLevel;
      }

      var length = rsBlock.length / 3;

      var list = [];

      for (var i = 0; i < length; i += 1) {

        var count = rsBlock[i * 3 + 0];
        var totalCount = rsBlock[i * 3 + 1];
        var dataCount = rsBlock[i * 3 + 2];

        for (var j = 0; j < count; j += 1) {
          list.push(qrRSBlock(totalCount, dataCount) );
        }
      }

      return list;
    };

    return _this;
  }();

  //---------------------------------------------------------------------
  // qrBitBuffer
  //---------------------------------------------------------------------

  var qrBitBuffer = function() {

    var _buffer = [];
    var _length = 0;

    var _this = {};

    _this.getBuffer = function() {
      return _buffer;
    };

    _this.getAt = function(index) {
      var bufIndex = Math.floor(index / 8);
      return ( (_buffer[bufIndex] >>> (7 - index % 8) ) & 1) == 1;
    };

    _this.put = function(num, length) {
      for (var i = 0; i < length; i += 1) {
        _this.putBit( ( (num >>> (length - i - 1) ) & 1) == 1);
      }
    };

    _this.getLengthInBits = function() {
      return _length;
    };

    _this.putBit = function(bit) {

      var bufIndex = Math.floor(_length / 8);
      if (_buffer.length <= bufIndex) {
        _buffer.push(0);
      }

      if (bit) {
        _buffer[bufIndex] |= (0x80 >>> (_length % 8) );
      }

      _length += 1;
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // qrNumber
  //---------------------------------------------------------------------

  var qrNumber = function(data) {

    var _mode = QRMode.MODE_NUMBER;
    var _data = data;

    var _this = {};

    _this.getMode = function() {
      return _mode;
    };

    _this.getLength = function(buffer) {
      return _data.length;
    };

    _this.write = function(buffer) {

      var data = _data;

      var i = 0;

      while (i + 2 < data.length) {
        buffer.put(strToNum(data.substring(i, i + 3) ), 10);
        i += 3;
      }

      if (i < data.length) {
        if (data.length - i == 1) {
          buffer.put(strToNum(data.substring(i, i + 1) ), 4);
        } else if (data.length - i == 2) {
          buffer.put(strToNum(data.substring(i, i + 2) ), 7);
        }
      }
    };

    var strToNum = function(s) {
      var num = 0;
      for (var i = 0; i < s.length; i += 1) {
        num = num * 10 + chatToNum(s.charAt(i) );
      }
      return num;
    };

    var chatToNum = function(c) {
      if ('0' <= c && c <= '9') {
        return c.charCodeAt(0) - '0'.charCodeAt(0);
      }
      throw 'illegal char :' + c;
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // qrAlphaNum
  //---------------------------------------------------------------------

  var qrAlphaNum = function(data) {

    var _mode = QRMode.MODE_ALPHA_NUM;
    var _data = data;

    var _this = {};

    _this.getMode = function() {
      return _mode;
    };

    _this.getLength = function(buffer) {
      return _data.length;
    };

    _this.write = function(buffer) {

      var s = _data;

      var i = 0;

      while (i + 1 < s.length) {
        buffer.put(
          getCode(s.charAt(i) ) * 45 +
          getCode(s.charAt(i + 1) ), 11);
        i += 2;
      }

      if (i < s.length) {
        buffer.put(getCode(s.charAt(i) ), 6);
      }
    };

    var getCode = function(c) {

      if ('0' <= c && c <= '9') {
        return c.charCodeAt(0) - '0'.charCodeAt(0);
      } else if ('A' <= c && c <= 'Z') {
        return c.charCodeAt(0) - 'A'.charCodeAt(0) + 10;
      } else {
        switch (c) {
        case ' ' : return 36;
        case '$' : return 37;
        case '%' : return 38;
        case '*' : return 39;
        case '+' : return 40;
        case '-' : return 41;
        case '.' : return 42;
        case '/' : return 43;
        case ':' : return 44;
        default :
          throw 'illegal char :' + c;
        }
      }
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // qr8BitByte
  //---------------------------------------------------------------------

  var qr8BitByte = function(data) {

    var _mode = QRMode.MODE_8BIT_BYTE;
    var _data = data;
    var _bytes = qrcode.stringToBytes(data);

    var _this = {};

    _this.getMode = function() {
      return _mode;
    };

    _this.getLength = function(buffer) {
      return _bytes.length;
    };

    _this.write = function(buffer) {
      for (var i = 0; i < _bytes.length; i += 1) {
        buffer.put(_bytes[i], 8);
      }
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // qrKanji
  //---------------------------------------------------------------------

  var qrKanji = function(data) {

    var _mode = QRMode.MODE_KANJI;
    var _data = data;

    var stringToBytes = qrcode.stringToBytesFuncs['SJIS'];
    if (!stringToBytes) {
      throw 'sjis not supported.';
    }
    !function(c, code) {
      // self test for sjis support.
      var test = stringToBytes(c);
      if (test.length != 2 || ( (test[0] << 8) | test[1]) != code) {
        throw 'sjis not supported.';
      }
    }('\u53cb', 0x9746);

    var _bytes = stringToBytes(data);

    var _this = {};

    _this.getMode = function() {
      return _mode;
    };

    _this.getLength = function(buffer) {
      return ~~(_bytes.length / 2);
    };

    _this.write = function(buffer) {

      var data = _bytes;

      var i = 0;

      while (i + 1 < data.length) {

        var c = ( (0xff & data[i]) << 8) | (0xff & data[i + 1]);

        if (0x8140 <= c && c <= 0x9FFC) {
          c -= 0x8140;
        } else if (0xE040 <= c && c <= 0xEBBF) {
          c -= 0xC140;
        } else {
          throw 'illegal char at ' + (i + 1) + '/' + c;
        }

        c = ( (c >>> 8) & 0xff) * 0xC0 + (c & 0xff);

        buffer.put(c, 13);

        i += 2;
      }

      if (i < data.length) {
        throw 'illegal char at ' + (i + 1);
      }
    };

    return _this;
  };

  //=====================================================================
  // GIF Support etc.
  //

  //---------------------------------------------------------------------
  // byteArrayOutputStream
  //---------------------------------------------------------------------

  var byteArrayOutputStream = function() {

    var _bytes = [];

    var _this = {};

    _this.writeByte = function(b) {
      _bytes.push(b & 0xff);
    };

    _this.writeShort = function(i) {
      _this.writeByte(i);
      _this.writeByte(i >>> 8);
    };

    _this.writeBytes = function(b, off, len) {
      off = off || 0;
      len = len || b.length;
      for (var i = 0; i < len; i += 1) {
        _this.writeByte(b[i + off]);
      }
    };

    _this.writeString = function(s) {
      for (var i = 0; i < s.length; i += 1) {
        _this.writeByte(s.charCodeAt(i) );
      }
    };

    _this.toByteArray = function() {
      return _bytes;
    };

    _this.toString = function() {
      var s = '';
      s += '[';
      for (var i = 0; i < _bytes.length; i += 1) {
        if (i > 0) {
          s += ',';
        }
        s += _bytes[i];
      }
      s += ']';
      return s;
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // base64EncodeOutputStream
  //---------------------------------------------------------------------

  var base64EncodeOutputStream = function() {

    var _buffer = 0;
    var _buflen = 0;
    var _length = 0;
    var _base64 = '';

    var _this = {};

    var writeEncoded = function(b) {
      _base64 += String.fromCharCode(encode(b & 0x3f) );
    };

    var encode = function(n) {
      if (n < 0) {
        // error.
      } else if (n < 26) {
        return 0x41 + n;
      } else if (n < 52) {
        return 0x61 + (n - 26);
      } else if (n < 62) {
        return 0x30 + (n - 52);
      } else if (n == 62) {
        return 0x2b;
      } else if (n == 63) {
        return 0x2f;
      }
      throw 'n:' + n;
    };

    _this.writeByte = function(n) {

      _buffer = (_buffer << 8) | (n & 0xff);
      _buflen += 8;
      _length += 1;

      while (_buflen >= 6) {
        writeEncoded(_buffer >>> (_buflen - 6) );
        _buflen -= 6;
      }
    };

    _this.flush = function() {

      if (_buflen > 0) {
        writeEncoded(_buffer << (6 - _buflen) );
        _buffer = 0;
        _buflen = 0;
      }

      if (_length % 3 != 0) {
        // padding
        var padlen = 3 - _length % 3;
        for (var i = 0; i < padlen; i += 1) {
          _base64 += '=';
        }
      }
    };

    _this.toString = function() {
      return _base64;
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // base64DecodeInputStream
  //---------------------------------------------------------------------

  var base64DecodeInputStream = function(str) {

    var _str = str;
    var _pos = 0;
    var _buffer = 0;
    var _buflen = 0;

    var _this = {};

    _this.read = function() {

      while (_buflen < 8) {

        if (_pos >= _str.length) {
          if (_buflen == 0) {
            return -1;
          }
          throw 'unexpected end of file./' + _buflen;
        }

        var c = _str.charAt(_pos);
        _pos += 1;

        if (c == '=') {
          _buflen = 0;
          return -1;
        } else if (c.match(/^\s$/) ) {
          // ignore if whitespace.
          continue;
        }

        _buffer = (_buffer << 6) | decode(c.charCodeAt(0) );
        _buflen += 6;
      }

      var n = (_buffer >>> (_buflen - 8) ) & 0xff;
      _buflen -= 8;
      return n;
    };

    var decode = function(c) {
      if (0x41 <= c && c <= 0x5a) {
        return c - 0x41;
      } else if (0x61 <= c && c <= 0x7a) {
        return c - 0x61 + 26;
      } else if (0x30 <= c && c <= 0x39) {
        return c - 0x30 + 52;
      } else if (c == 0x2b) {
        return 62;
      } else if (c == 0x2f) {
        return 63;
      } else {
        throw 'c:' + c;
      }
    };

    return _this;
  };

  //---------------------------------------------------------------------
  // gifImage (B/W)
  //---------------------------------------------------------------------

  var gifImage = function(width, height) {

    var _width = width;
    var _height = height;
    var _data = new Array(width * height);

    var _this = {};

    _this.setPixel = function(x, y, pixel) {
      _data[y * _width + x] = pixel;
    };

    _this.write = function(out) {

      //---------------------------------
      // GIF Signature

      out.writeString('GIF87a');

      //---------------------------------
      // Screen Descriptor

      out.writeShort(_width);
      out.writeShort(_height);

      out.writeByte(0x80); // 2bit
      out.writeByte(0);
      out.writeByte(0);

      //---------------------------------
      // Global Color Map

      // black
      out.writeByte(0x00);
      out.writeByte(0x00);
      out.writeByte(0x00);

      // white
      out.writeByte(0xff);
      out.writeByte(0xff);
      out.writeByte(0xff);

      //---------------------------------
      // Image Descriptor

      out.writeString(',');
      out.writeShort(0);
      out.writeShort(0);
      out.writeShort(_width);
      out.writeShort(_height);
      out.writeByte(0);

      //---------------------------------
      // Local Color Map

      //---------------------------------
      // Raster Data

      var lzwMinCodeSize = 2;
      var raster = getLZWRaster(lzwMinCodeSize);

      out.writeByte(lzwMinCodeSize);

      var offset = 0;

      while (raster.length - offset > 255) {
        out.writeByte(255);
        out.writeBytes(raster, offset, 255);
        offset += 255;
      }

      out.writeByte(raster.length - offset);
      out.writeBytes(raster, offset, raster.length - offset);
      out.writeByte(0x00);

      //---------------------------------
      // GIF Terminator
      out.writeString(';');
    };

    var bitOutputStream = function(out) {

      var _out = out;
      var _bitLength = 0;
      var _bitBuffer = 0;

      var _this = {};

      _this.write = function(data, length) {

        if ( (data >>> length) != 0) {
          throw 'length over';
        }

        while (_bitLength + length >= 8) {
          _out.writeByte(0xff & ( (data << _bitLength) | _bitBuffer) );
          length -= (8 - _bitLength);
          data >>>= (8 - _bitLength);
          _bitBuffer = 0;
          _bitLength = 0;
        }

        _bitBuffer = (data << _bitLength) | _bitBuffer;
        _bitLength = _bitLength + length;
      };

      _this.flush = function() {
        if (_bitLength > 0) {
          _out.writeByte(_bitBuffer);
        }
      };

      return _this;
    };

    var getLZWRaster = function(lzwMinCodeSize) {

      var clearCode = 1 << lzwMinCodeSize;
      var endCode = (1 << lzwMinCodeSize) + 1;
      var bitLength = lzwMinCodeSize + 1;

      // Setup LZWTable
      var table = lzwTable();

      for (var i = 0; i < clearCode; i += 1) {
        table.add(String.fromCharCode(i) );
      }
      table.add(String.fromCharCode(clearCode) );
      table.add(String.fromCharCode(endCode) );

      var byteOut = byteArrayOutputStream();
      var bitOut = bitOutputStream(byteOut);

      // clear code
      bitOut.write(clearCode, bitLength);

      var dataIndex = 0;

      var s = String.fromCharCode(_data[dataIndex]);
      dataIndex += 1;

      while (dataIndex < _data.length) {

        var c = String.fromCharCode(_data[dataIndex]);
        dataIndex += 1;

        if (table.contains(s + c) ) {

          s = s + c;

        } else {

          bitOut.write(table.indexOf(s), bitLength);

          if (table.size() < 0xfff) {

            if (table.size() == (1 << bitLength) ) {
              bitLength += 1;
            }

            table.add(s + c);
          }

          s = c;
        }
      }

      bitOut.write(table.indexOf(s), bitLength);

      // end code
      bitOut.write(endCode, bitLength);

      bitOut.flush();

      return byteOut.toByteArray();
    };

    var lzwTable = function() {

      var _map = {};
      var _size = 0;

      var _this = {};

      _this.add = function(key) {
        if (_this.contains(key) ) {
          throw 'dup key:' + key;
        }
        _map[key] = _size;
        _size += 1;
      };

      _this.size = function() {
        return _size;
      };

      _this.indexOf = function(key) {
        return _map[key];
      };

      _this.contains = function(key) {
        return typeof _map[key] != 'undefined';
      };

      return _this;
    };

    return _this;
  };

  var createDataURL = function(width, height, getPixel) {
    var gif = gifImage(width, height);
    for (var y = 0; y < height; y += 1) {
      for (var x = 0; x < width; x += 1) {
        gif.setPixel(x, y, getPixel(x, y) );
      }
    }

    var b = byteArrayOutputStream();
    gif.write(b);

    var base64 = base64EncodeOutputStream();
    var bytes = b.toByteArray();
    for (var i = 0; i < bytes.length; i += 1) {
      base64.writeByte(bytes[i]);
    }
    base64.flush();

    return 'data:image/gif;base64,' + base64;
  };

  //---------------------------------------------------------------------
  // returns qrcode function.

  return qrcode;
}();

// multibyte support
!function() {

  qrcode.stringToBytesFuncs['UTF-8'] = function(s) {
    // http://stackoverflow.com/questions/18729405/how-to-convert-utf8-string-to-byte-array
    function toUTF8Array(str) {
      var utf8 = [];
      for (var i=0; i < str.length; i++) {
        var charcode = str.charCodeAt(i);
        if (charcode < 0x80) utf8.push(charcode);
        else if (charcode < 0x800) {
          utf8.push(0xc0 | (charcode >> 6),
              0x80 | (charcode & 0x3f));
        }
        else if (charcode < 0xd800 || charcode >= 0xe000) {
          utf8.push(0xe0 | (charcode >> 12),
              0x80 | ((charcode>>6) & 0x3f),
              0x80 | (charcode & 0x3f));
        }
        // surrogate pair
        else {
          i++;
          // UTF-16 encodes 0x10000-0x10FFFF by
          // subtracting 0x10000 and splitting the
          // 20 bits of 0x0-0xFFFFF into two halves
          charcode = 0x10000 + (((charcode & 0x3ff)<<10)
            | (str.charCodeAt(i) & 0x3ff));
          utf8.push(0xf0 | (charcode >>18),
              0x80 | ((charcode>>12) & 0x3f),
              0x80 | ((charcode>>6) & 0x3f),
              0x80 | (charcode & 0x3f));
        }
      }
      return utf8;
    }
    return toUTF8Array(s);
  };

}();

(function (factory) {
  if (typeof define === 'function' && define.amd) {
      define([], factory);
  } else if (typeof exports === 'object') {
      module.exports = factory();
  }
}(function () {
    return qrcode;
}));

{
"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// Text that citizens and officials typed (grievances, messages, notices...): shown in the chosen language (see utScan).
const ut = v => { const x = String(v ?? ""); return x.trim() ? `<span class="ut">${esc(x)}</span>` : esc(x); };
const store = { get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
const TZ = "Asia/Kolkata";

// ------------------------------------------------------------------ language
let LANG = store.get("sp_lang", (navigator.language || "en").slice(0, 2));
if (!I18N[LANG]) LANG = "en";
const t = (k, v) => { let s = (I18N[LANG] && I18N[LANG][k]) || I18N.en[k] || k; if (v) for (const x in v) s = s.split("{" + x + "}").join(v[x]); return s; };
const tv = x => (I18N[LANG] && I18N[LANG]._v && I18N[LANG]._v[x]) || x;
// Meeting titles are stored as "Grama Sabha – <occasion>"; show the kind in the chosen language.
const mT = m => m && m.kind && m.occasion && ["gram", "mahila", "special"].includes(m.kind) ? t("k_" + m.kind) + " – " + m.occasion : (m && m.title) || "";
const loc = () => (I18N[LANG] && I18N[LANG]._locale) || "en-IN";
const fDate = ts => new Intl.DateTimeFormat(loc(), { timeZone: TZ, day: "numeric", month: "short", year: "numeric" }).format(ts * 1000);
const fTime = ts => new Intl.DateTimeFormat(loc(), { timeZone: TZ, hour: "numeric", minute: "2-digit" }).format(ts * 1000);
const fDT = ts => fDate(ts) + ", " + fTime(ts);
const num = (v, d = 2) => v == null ? "" : Number(v).toLocaleString(loc(), { maximumFractionDigits: d, minimumFractionDigits: 0 });
const rupees = v => v == null ? "" : "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const fromLocal = v => { const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(v || ""); return m ? Date.UTC(+m[1], m[2] - 1, +m[3], +m[4], +m[5]) / 1000 - 19800 : NaN; };
const toLocal = ts => new Date((ts + 19800) * 1000).toISOString().slice(0, 16);
function applyLang() {
  document.documentElement.lang = LANG; document.documentElement.dir = (I18N[LANG] && I18N[LANG]._dir) || "ltr";
  $$("[data-i]").forEach(e => e.textContent = t(e.dataset.i));
  $$("[data-ia]").forEach(e => e.setAttribute("aria-label", t(e.dataset.ia)));
  $$(".brand .tn").forEach(e => { e.hidden = LANG === "ta"; });
  $$("[data-ip]").forEach(e => e.placeholder = t(e.dataset.ip));
  $$(".langSel").forEach(s => s.value = LANG);
}

// ------------------------------------------------------------------ API
// Server messages are English. Show them in the chosen language: the exact message when translated (numbers kept),
// otherwise a translated message for that kind of error, so no English is left on screen.
function trErr(m, status) {
  if (LANG === "en" || !I18N[LANG]) return m;
  const E = I18N[LANG]._e || {}, nums = String(m).match(/\d+/g) || [];
  const hit = E[m] || E[String(m).replace(/\d+/g, "{n}")];
  if (hit) { let i = 0; return hit.replace(/\{n\}/g, () => nums[i++] ?? ""); }
  const k = "err_s" + (status >= 500 ? 500 : status);
  return I18N[LANG][k] || t("err_generic");
}
// PAI rounds of the scores on this site, from the server. PAI 3.0 (FY 2025-26) scores were not published yet on 6 Dec 2026.
let PAIV = { latest: { name: "PAI 2.0", year: "2023-24" }, previous: { name: "PAI 1.0", year: "2022-23" }, pai3: { published: false } };
const paiL = () => `${PAIV.latest.name} (${PAIV.latest.year})`, paiP = () => PAIV.previous ? `${PAIV.previous.name} (${PAIV.previous.year})` : "";
const pai3Note = () => PAIV.pai3 && !PAIV.pai3.published ? `<p class="msg show w">${t("pai3_pending", { l: paiL() })}</p>` : "";
// ------------------------------------------------------------------ offline: changes made without internet wait in this
// device's storage (IndexedDB, photos included) and are sent in order when the connection is back. Sign-in, attendance
// check-in (its code changes every few minutes), the assistant and health records need the internet and are never queued.
const OQ_SKIP = /^\/api\/(translate|auth\/|checkin|chat|hrm\/|live-codes|schemes\/translate|admin\/mail|sms|ping)/;
const OQ = {
  db() { return this._db = this._db || new Promise((ok, no) => { const r = indexedDB.open("msabha-offline", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("q", { keyPath: "id", autoIncrement: true }); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); }); },
  async run(mode, fn) { const db = await this.db(); return new Promise((ok, no) => { const tx = db.transaction("q", mode); const st = tx.objectStore("q"); const out = fn(st);
    tx.oncomplete = () => ok(out && out.result !== undefined ? out.result : out); tx.onerror = () => no(tx.error); }); },
  add(item) { return this.run("readwrite", st => st.add(item)); },
  all() { return this.run("readonly", st => st.getAll()); },
  del(id) { return this.run("readwrite", st => st.delete(id)); },
};
async function queueOffline(path, o) {
  const item = { path, method: o.method, at: Date.now(), user: ME ? ME.id : null };
  if (o.form) item.form = [...o.form.entries()]; else if (o.body !== undefined) item.body = o.body;
  await OQ.add(item); offlineBar();
  setTimeout(() => toast(t("off_queued")), 60);  // after the caller's own "Saved" message
  return { queued: true, ok: true, ref: "" };
}
let syncing = false;
async function syncOffline() {
  if (syncing || !navigator.onLine || !window.indexedDB) return; syncing = true; let sent = 0;
  try {
    for (const it of await OQ.all()) {
      if (it.user && ME && it.user !== ME.id) continue;  // another account's change on a shared phone waits for that account
      const opt = { method: it.method, credentials: "same-origin", headers: { "X-SP-Request": "1" } };
      if (it.form) { const f = new FormData(); it.form.forEach(([k, v]) => f.append(k, v)); opt.body = f; }
      else if (it.body !== undefined) { opt.body = JSON.stringify(it.body); opt.headers["Content-Type"] = "application/json"; }
      let r; try { r = await fetch(it.path, opt); } catch (e) { break; }  // still offline: try again later
      if (r.status >= 500 || r.status === 429) break;
      await OQ.del(it.id);
      if (r.ok) sent++; else { let m = ""; try { m = (await r.json()).detail; } catch (e) {} toast(t("off_failed", { e: typeof m === "string" && m ? trErr(m, r.status) : "HTTP " + r.status }), true); }
    }
  } catch (e) {} finally { syncing = false; }
  offlineBar();
  if (sent) { toast(t("off_synced", { n: sent })); if (ME) render(); }
}
async function offlineBar() {
  let n = 0; try { if (window.indexedDB) n = (await OQ.all()).length; } catch (e) {}
  let b = $("#offBar");
  if (navigator.onLine && !n) { if (b) b.remove(); return; }
  if (!b) { b = document.createElement("div"); b.id = "offBar"; b.className = "offbar"; b.setAttribute("role", "status"); document.body.prepend(b); }
  b.innerHTML = `<div class="wrap">${navigator.onLine ? "" : "📴 " + esc(t("off_banner"))}${n ? ` <b>${esc(t("off_pending", { n }))}</b>` : ""}</div>`;
}
// ------------------------------------------------------------------ typed text in the chosen language. Everything marked
// with ut() (grievances and their updates, citizen-official messages, notices, suggestions, resolutions, works, camps...)
// is translated into the language picked at the top, whatever language it was typed in. Translations are kept on this
// device (instant next time) and on the server (instant for everyone). Hover a translated text to see the original.
const UT_SCRIPT = { ta: /[\u0B80-\u0BFF]/, hi: /[\u0900-\u097F]/, mr: /[\u0900-\u097F]/, te: /[\u0C00-\u0C7F]/, kn: /[\u0C80-\u0CFF]/,
  ml: /[\u0D00-\u0D7F]/, bn: /[\u0980-\u09FF]/, gu: /[\u0A80-\u0AFF]/, pa: /[\u0A00-\u0A7F]/, or: /[\u0B00-\u0B7F]/, ur: /[\u0600-\u06FF]/ };
const UT_ANY = /[\u0600-\u06FF\u0900-\u0DFF]/;
const utSame = (x, l) => l === "en" ? !UT_ANY.test(x) : UT_SCRIPT[l] ? UT_SCRIPT[l].test(x) : false;  // already in that script
const utNeeds = x => /\p{L}{2}/u.test(x);  // only real words (not numbers, dates, codes)
const UTC = {};
const utCache = l => UTC[l] = UTC[l] || store.get("sp_ut_" + l, {});
// A text the translator could not do just now is never kept as "done": it is tried again after 8 s, 16 s, 32 s, 64 s
// (and on the next visit), so one failed request no longer leaves English on screen for good.
const UTF = {};
let utBusy = false, utTimer = null, utRetry = null;
function utScan() { clearTimeout(utTimer); utTimer = setTimeout(utRun, 60); }
async function utRun() {
  const l = LANG, C = utCache(l), F = UTF[l] = UTF[l] || {}, want = [], now = Date.now();
  let next = Infinity;
  for (const el of $$(".ut")) {
    if (el.dataset.src === undefined) el.dataset.src = el.textContent;
    if (el.dataset.lang === l) continue;
    const src = el.dataset.src;
    if (!utNeeds(src) || utSame(src, l)) { if (el.textContent !== src) el.textContent = src; el.removeAttribute("title"); el.classList.remove("utr"); el.dataset.lang = l; continue; }
    if (C[src] !== undefined && C[src] !== src) { el.textContent = C[src]; el.title = src; el.classList.add("utr"); el.dataset.lang = l; continue; }
    if (el.textContent !== src) { el.textContent = src; el.removeAttribute("title"); el.classList.remove("utr"); }  // not the old language's text meanwhile
    const f = F[src];
    if (f && f.n >= 5) continue;  // tried enough on this page; the next visit tries again
    if (f && f.at > now) { next = Math.min(next, f.at); continue; }
    want.push(src);
  }
  clearTimeout(utRetry);
  if (next < Infinity) utRetry = setTimeout(utRun, next - now + 50);
  if (!want.length || utBusy || !navigator.onLine) return;
  utBusy = true;
  let batch = [], size = 0;
  for (const x of [...new Set(want)]) { if (batch.length >= 30 || (batch.length && size + x.length > 9000)) break; batch.push(x); size += x.length; }
  const fail = x => { const f = F[x] || { n: 0 }; f.n++; f.at = Date.now() + 4000 * 2 ** f.n; F[x] = f; };
  try {
    const r = await api("/api/translate", { method: "POST", body: { texts: batch, to: l }, timeout: 55000 });
    batch.forEach((x, i) => { const y = String((r.texts || [])[i] || "").trim(); if (y && y !== x.trim()) { C[x] = y; delete F[x]; } else { delete C[x]; fail(x); } });
    const keys = Object.keys(C); if (keys.length > 1500) keys.slice(0, keys.length - 1500).forEach(k => delete C[k]);
    store.set("sp_ut_" + l, C);
  } catch (e) { batch.forEach(fail); }  // offline or busy: shown as typed for now, tried again shortly
  utBusy = false;
  utRun();  // the rest of the page, or the language picked while this was running
}
// Phones show tables as stacked cards: every cell gets its column name as a small label (from the table head), and a cell
// whose column has no name (the row title, a bar, a button) takes the full width instead of leaving an empty gap.
function stackLabels() {
  for (const tb of document.querySelectorAll("table.stack")) {
    const hs = [...tb.querySelectorAll("thead th")].map(h => h.textContent.trim());
    for (const tr of tb.querySelectorAll("tbody tr")) {
      if (tr.dataset.sl === String(hs.length)) continue;
      tr.dataset.sl = hs.length;
      let i = 0;
      for (const td of tr.children) {
        const span = +td.getAttribute("colspan") || 1;
        if (span > 1 || !hs[i]) td.classList.add("full"); else if (!td.dataset.l) td.dataset.l = hs[i];
        i += span;
      }
    }
  }
}
let slQ = 0;
new MutationObserver(ms => { if (ms.some(m => m.addedNodes.length)) { utScan(); if (!slQ) slQ = requestAnimationFrame(() => { slQ = 0; stackLabels(); }); } }).observe(document.body, { childList: true, subtree: true });
addEventListener("online", () => { offlineBar(); syncOffline(); utScan(); });
addEventListener("offline", offlineBar);
async function api(path, o = {}) {
  const opt = { method: o.method || "GET", credentials: "same-origin", headers: { "X-SP-Request": "1" } };
  const write = opt.method !== "GET" && opt.method !== "HEAD", canQueue = write && !OQ_SKIP.test(path) && !!window.indexedDB;
  if (canQueue && !navigator.onLine) return queueOffline(path, { ...o, method: opt.method });
  if (o.form) opt.body = o.form; else if (o.body !== undefined) { opt.body = JSON.stringify(o.body); opt.headers["Content-Type"] = "application/json"; }
  let tm = null; if (o.timeout) { const ac = new AbortController(); opt.signal = ac.signal; tm = setTimeout(() => ac.abort(), o.timeout); }
  let r; try { r = await fetch(path, opt); } catch (e) {
    if (canQueue && e.name !== "AbortError" && !navigator.onLine) return queueOffline(path, { ...o, method: opt.method });
    const x = new Error(e.name === "AbortError" ? t("err_timeout") : navigator.onLine ? t("err_server") : (write ? t("off_need_net") : t("err_offline"))); x.status = e.name === "AbortError" ? 408 : 0; throw x; } finally { if (tm) clearTimeout(tm); }
  if (r.headers.get("x-sp-offline") === "none") { const x = new Error(t("err_offline")); x.status = 0; throw x; }  // offline, never opened before
  let d = null; try { d = await r.json(); } catch (e) {}
  if (d && d.meta && d.meta.latest) PAIV = d.meta;  // which PAI round the scores are (PAI 2.0 now; PAI 3.0 once published)
  if (!r.ok) {
    if (r.status === 401 && ME && !path.startsWith("/api/auth/")) { ME = null; go("login"); }
    let m = d && d.detail; if (Array.isArray(m)) m = m.map(x => String(x.msg || "").replace(/^Value error, /, "")).join(" ");
    // No reason from our API (e.g. the hosting platform's own error page): show the status code so it can be traced.
    const e = new Error(m ? trErr(m, r.status) : (t("err_generic") + " (HTTP " + r.status + (r.headers.get("x-vercel-error") ? ", " + r.headers.get("x-vercel-error") : "") + ")")); e.status = r.status; throw e;
  }
  return d;
}
const say = (el, ok, html) => { if (!el) return; el.className = "msg show " + (ok ? "ok" : "b"); el.innerHTML = html; };
let toastT; const toast = (m, bad) => { const e = $("#toast"); e.textContent = m; e.className = "toast" + (bad ? " b" : ""); e.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => e.hidden = true, 3800); };
// Phone numbers (helplines, officials, doctors): a tap opens the dialler only on phones. On laptops and desktops a tel: link
// would try to open a calling app (or show an error), so there the click copies the number instead and nothing opens.
const CAN_CALL = (() => { try { const ua = navigator.userAgent || "";
  if (navigator.userAgentData && typeof navigator.userAgentData.mobile === "boolean") return navigator.userAgentData.mobile;
  return /Android|iPhone|iPod|Windows Phone|Mobile|KaiOS/i.test(ua) || (/iPad|Macintosh/.test(ua) && navigator.maxTouchPoints > 1 && matchMedia("(pointer:coarse)").matches);
} catch (e) { return false; } })();
document.documentElement.classList.toggle("nocall", !CAN_CALL);
document.addEventListener("click", ev => {
  const a = ev.target.closest && ev.target.closest("a[href^='tel:']"); if (!a || CAN_CALL) return;
  ev.preventDefault();
  const n = decodeURIComponent(a.getAttribute("href").slice(4));
  const ok = () => toast(t("num_copied", { n }) + " · " + t("num_call_phone"));
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(n).then(ok, ok); else ok();
}, true);
document.addEventListener("mouseover", ev => { const a = !CAN_CALL && ev.target.closest && ev.target.closest("a[href^='tel:']"); if (a && !a.title) a.title = t("num_call_phone"); });
document.addEventListener("click", ev => { if (ev.target.closest && ev.target.closest("[data-print]")) window.print(); });  // no inline handlers (security policy)
// Downloads (reports, CSV lists): fetched first, so a server error shows a message instead of saving an empty or broken file.
document.addEventListener("click", async ev => {
  const a = ev.target.closest && ev.target.closest("a[download][href^='/api/']"); if (!a || ev.ctrlKey || ev.metaKey) return;
  ev.preventDefault(); if (a.classList.contains("loading")) return;
  a.classList.add("loading");
  try {
    let r; try { r = await fetch(a.getAttribute("href"), { credentials: "same-origin", headers: { "X-SP-Request": "1" } }); } catch (e) { throw new Error(navigator.onLine ? t("err_server") : t("err_offline")); }
    if (!r.ok) { let m = ""; try { m = (await r.json()).detail; } catch (e) {} throw new Error(m ? trErr(String(m), r.status) : t("err_generic") + " (HTTP " + r.status + ")"); }
    const blob = await r.blob(); if (blob.size < 20) throw new Error(t("dl_empty"));
    const cd = r.headers.get("content-disposition") || ""; const m = cd.match(/filename="?([^";]+)"?/);
    const u = URL.createObjectURL(blob), x = document.createElement("a"); x.href = u; x.download = (m && m[1]) || a.getAttribute("download") || "report.csv";
    document.body.appendChild(x); x.click(); x.remove(); setTimeout(() => URL.revokeObjectURL(u), 4000); toast(t("dl_done"));
  } catch (e) { toast(e.message, true); } finally { a.classList.remove("loading"); }
});
async function busy(el, fn) { el.classList.add("loading"); try { return await fn(); } finally { el.classList.remove("loading"); } }
const pill = (c, s) => `<span class="pill ${c}">${esc(s)}</span>`;
const bar = (p, col) => `<div class="bar"><i style="width:${Math.max(0, Math.min(100, p || 0))}%${col ? ";background:" + col : ""}"></i></div>`;
const kpi = (v, l) => `<div class="kpi"><b>${esc(v)}</b><small>${esc(l)}</small></div>`;
// Only figures that exist: a number nobody has recorded or published (0, "–", "0 / 0", ₹0) is left out, not shown as zero.
const known = v => !(v == null || v === 0 || v === "" || /^(–|-|0|₹0|0%|0 \/ 0|₹0 \/ ₹0)$/.test(String(v).trim()));
const kpiIf = (v, l) => known(v) ? kpi(v, l) : "";
const kpiRow = (cls, ...items) => { const h = items.join(""); return h ? `<div class="kpis${cls ? " " + cls : ""}">${h}</div>` : ""; };
const empty = s => `<div class="empty">${esc(s)}</div>`;
const gradeCls = g => !g ? "w" : (g === "A+" || g === "A") ? "ok" : g === "B" ? "w" : "b";
const gradeLbl = g => g ? `${g.grade} · ${t("grade_" + g.grade)}` : "";
const scoreCol = s => s == null ? "var(--line)" : s >= 75 ? "var(--ok)" : s >= 60 ? "#7a9a1f" : s >= 40 ? "var(--warn)" : "var(--bad)";
const MOB = /^[6-9]\d{9}$/;
const tel = p => p ? `<a href="tel:${esc(p)}">${esc(p)}</a>` : "";
// A small street map with a pin (OpenStreetMap tiles), plus a link to open the full map.
const mapBox = (la, lo) => { const z = 17, n = 2 ** z, x = (lo + 180) / 360 * n, r = la * Math.PI / 180, y = (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n;
  const tx = Math.floor(x), ty = Math.floor(y), px = Math.round((x - tx) * 256), py = Math.round((y - ty) * 256); let h = "";
  for (let dx = -2; dx <= 2; dx++) for (let dy = -1; dy <= 1; dy++) h += `<img src="https://tile.openstreetmap.org/${z}/${tx + dx}/${ty + dy}.png" referrerpolicy="origin" loading="lazy" style="left:calc(50% + ${dx * 256 - px}px);top:calc(50% + ${dy * 256 - py}px)" alt="">`;
  return `<div class="omap" role="img" aria-label="${esc(t("location"))}">${h}<i class="pin"></i></div><small class="muted">© OpenStreetMap · ${mapLink(la, lo)} · <a href="https://www.google.com/maps?q=${encodeURIComponent(la)},${encodeURIComponent(lo)}" target="_blank" rel="noopener">Google ${t("map")}</a> · ${Number(la).toFixed(5)}, ${Number(lo).toFixed(5)}</small>`; };
const asg = a => String(a || "").replace(/^Panchayat Secretary, (.+) Village Panchayat$/, (_, g) => t("assignee_secretary", { gp: g })).replace(/\(([^()]+)\)$/, (_, d) => "(" + tv(d) + ")");
const mapLink = (la, lo) => `<a href="https://www.openstreetmap.org/?mlat=${encodeURIComponent(la)}&mlon=${encodeURIComponent(lo)}#map=18/${encodeURIComponent(la)}/${encodeURIComponent(lo)}" target="_blank" rel="noopener">${t("map")}</a>`;
function getPos() { return new Promise(res => { if (!navigator.geolocation) return res(null); navigator.geolocation.getCurrentPosition(p => res([+p.coords.latitude.toFixed(6), +p.coords.longitude.toFixed(6)]), () => res(null), { enableHighAccuracy: true, timeout: 10000 }); }); }

// ------------------------------------------------------------------ dialog
const dlg = $("#dlg");
function openDlg(title, html, wide) { $("#dlgT").textContent = title; $("#dlgB").innerHTML = html; dlg.classList.toggle("wide", !!wide); try { dlg.showModal(); } catch (e) { dlg.setAttribute("open", ""); } return $("#dlgB"); }
$("#dlgX").addEventListener("click", () => dlg.close());
dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });

// ------------------------------------------------------------------ village picker (district → block → village)
// Cascading, searchable selector. Each level shows loading / empty / error states with a retry button.
// Lists are cached only after a successful load, so a failed request can be retried.
const PC = { b: {}, g: {} };
const uniq = rows => { const seen = new Set(); return (rows || []).filter(r => r && r.id != null && !seen.has(r.id) && seen.add(r.id)); };
// Location lists never change, so they are fetched once, kept in this browser for a week (instant next time), and a
// failed request is retried quietly a few times before the box shows an error with a Retry button.
const LOCV = "sp_loc1";
const locGet = k => { const c = store.get(LOCV, null); const e = c && c[k]; return e && Date.now() - e.at < 7 * 864e5 ? e.rows : null; };
const locPut = (k, rows) => { const c = store.get(LOCV, {}) || {}; c[k] = { at: Date.now(), rows };
  const ks = Object.keys(c); if (ks.length > 60) ks.sort((a, b) => c[a].at - c[b].at).slice(0, ks.length - 60).forEach(x => delete c[x]); store.set(LOCV, c); };
async function locFetch(k, url, field) {
  const hit = locGet(k); if (hit && hit.length) return hit;
  let err; for (let i = 0; i < 4; i++) {
    try { const rows = uniq((await api(url))[field]); if (rows.length) locPut(k, rows); return rows; }
    catch (e) { err = e; if (e.status && e.status < 500) break; await new Promise(r => setTimeout(r, 400 * (i + 1) * (i + 1))); } }
  throw err;
}
// One request per list even when several boxes ask at once; a failed one is forgotten so Retry asks again.
const once = (box, k, f) => box[k] || (box[k] = f().catch(e => { delete box[k]; throw e; }));
const districts = () => once(PC, "d", () => locFetch("d", "/api/pai/districts", "districts"));
const blocks = d => once(PC.b, d, () => locFetch("b" + d, "/api/pai/blocks?district_id=" + encodeURIComponent(d), "blocks"));
const gpsOf = (b, d) => once(PC.g, b + "_" + (d || ""), () => locFetch("g" + b + "_" + (d || ""), "/api/pai/gps?block_id=" + encodeURIComponent(b) + (d ? "&district_id=" + encodeURIComponent(d) : ""), "gps"));
districts().catch(() => {});  // start fetching the district list while the page draws
function picker(box, onPick, init) {
  // Three type-to-search boxes (district → block → village). Typing shows a live list of matching names; picking one
  // fills the next level. Every load carries a generation number, so a slow answer for an earlier choice can never
  // overwrite the current one (that is how a Kallakurichi block could stay under Ariyalur).
  const id = "p" + Math.random().toString(36).slice(2, 7);
  const lvl = (k, lab) => `<div class="plvl"><label for="${id}${k}">${t(lab)}</label>
     <div class="cbx"><input id="${id}${k}" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="${id}${k}l" autocomplete="off" placeholder="${esc(t("type_to_search"))}" disabled><button type="button" class="cbx-x" aria-label="${esc(t("clear"))}" hidden>×</button>
     <ul class="cbx-l" id="${id}${k}l" role="listbox" hidden></ul></div><div class="pstat" id="${id}${k}s" aria-live="polite"></div></div>`;
  box.innerHTML = `<div class="picker">${lvl("d", "district")}${lvl("b", "block")}${lvl("g", "village")}</div>
   <div class="psearch"><input type="search" id="${id}s" placeholder="${esc(t("search_village"))}" aria-label="${esc(t("search_village"))}"><div class="pres" id="${id}r"></div></div>`;
  const L = (k, next) => { const inp = $("#" + id + k, box); return { inp, list: $("#" + id + k + "l", box), x: inp.nextElementSibling, st: $("#" + id + k + "s", box), rows: [], val: null, gen: 0, act: -1, lab: r => r.name, sub: () => "" }; };
  const D = L("d"), B = L("b"), G = L("g"), S = $("#" + id + "s", box), R = $("#" + id + "r", box);
  G.sub = r => r.pai2 != null ? "PAI " + num(r.pai2) : "";
  const state = { gp: null };
  const status = (x, kind, msg, retry) => {
    x.st.className = "pstat" + (kind ? " " + kind : "");
    x.st.innerHTML = msg ? esc(msg) + (retry ? ` <button type="button" class="btn s">${t("retry")}</button>` : "") : "";
    if (retry) x.st.querySelector("button").addEventListener("click", retry);
  };
  const norm = s => s.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, "");
  const matches = x => { const q = norm(x.inp.value); if (!q || (x.val != null && x.inp.value === x.lab(x.rows.find(r => String(r.id) === String(x.val)) || {}))) return x.rows;
    const starts = [], has = []; x.rows.forEach(r => { const n = norm(x.lab(r)); if (n.startsWith(q)) starts.push(r); else if (n.includes(q)) has.push(r); }); return starts.concat(has); };
  const close = x => { x.list.hidden = true; x.inp.setAttribute("aria-expanded", "false"); x.act = -1; };
  const open = x => { if (x.inp.disabled) return; const rows = matches(x).slice(0, 200);
    x.list.innerHTML = rows.length ? rows.map((r, i) => `<li role="option" id="${x.list.id}${i}" data-id="${esc(r.id)}" aria-selected="${String(r.id) === String(x.val)}">${esc(x.lab(r))}${x.sub(r) ? ` <small>${esc(x.sub(r))}</small>` : ""}</li>`).join("") : `<li class="none">${esc(t("no_match"))}</li>`;
    x.list.hidden = false; x.inp.setAttribute("aria-expanded", "true"); x.act = -1; };
  const highlight = (x, i) => { const items = $$("li[data-id]", x.list); if (!items.length) return; x.act = (i + items.length) % items.length;
    items.forEach((li, j) => li.classList.toggle("act", j === x.act)); items[x.act].scrollIntoView({ block: "nearest" }); x.inp.setAttribute("aria-activedescendant", items[x.act].id); };
  const reset = x => { x.gen++; x.rows = []; x.val = null; x.inp.value = ""; x.inp.disabled = true; x.x.hidden = true; close(x); status(x, "", ""); };
  async function load(x, fetcher, keep) {
    reset(x); const gen = x.gen; status(x, "busy", t("loading"));
    let rows; try { rows = await fetcher(); }
    catch (e) { if (gen === x.gen) status(x, "b", (e && e.message) || t("err_generic"), () => load(x, fetcher, keep)); return false; }
    if (gen !== x.gen) return false;  // a newer choice replaced this one while it loaded
    x.rows = rows;
    if (!rows.length) { status(x, "w", t("no_options")); return false; }
    x.inp.disabled = false; status(x, "", "");
    if (keep != null) { const r = rows.find(r => String(r.id) === String(keep)); if (r) { x.val = r.id; x.inp.value = x.lab(r); x.x.hidden = false; } }
    return true;
  }
  const levels = [D, B, G];
  async function choose(x, r) {
    x.val = r.id; x.inp.value = x.lab(r); x.x.hidden = false; close(x); status(x, "", "");
    if (x === D) { reset(G); state.gp = null; await load(B, () => blocks(r.id)); if (!B.inp.disabled) B.inp.focus(); }
    else if (x === B) { state.gp = null; await load(G, () => gpsOf(r.id, D.val)); if (!G.inp.disabled) G.inp.focus(); }
    else { state.gp = +r.id; onPick(state.gp); }
  }
  function unchoose(x) { if (x.val == null) return; x.val = null; if (x === D) { reset(B); reset(G); } else if (x === B) reset(G); state.gp = null; }
  levels.forEach(x => {
    x.inp.addEventListener("focus", () => open(x));
    x.inp.addEventListener("click", () => open(x));
    x.inp.addEventListener("input", () => { unchoose(x); x.x.hidden = !x.inp.value; open(x); const n = $$("li[data-id]", x.list).length; status(x, n ? "" : "w", n ? "" : t("no_match")); });
    x.inp.addEventListener("keydown", e => {
      if (e.key === "ArrowDown") { e.preventDefault(); if (x.list.hidden) open(x); highlight(x, x.act + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); highlight(x, x.act - 1); }
      else if (e.key === "Enter") { const items = $$("li[data-id]", x.list); const li = items[x.act] || (items.length === 1 ? items[0] : null);
        if (!x.list.hidden && li) { e.preventDefault(); const r = x.rows.find(r => String(r.id) === li.dataset.id); if (r) choose(x, r); } }
      else if (e.key === "Escape") close(x);
    });
    x.inp.addEventListener("blur", () => setTimeout(() => { close(x);
      if (x.val == null && x.inp.value.trim()) { const m = matches(x); if (m.length === 1) choose(x, m[0]); } }, 150));
    x.list.addEventListener("mousedown", e => e.preventDefault());  // keep focus in the box while clicking an option
    x.list.addEventListener("click", e => { const li = e.target.closest("li[data-id]"); if (!li) return; const r = x.rows.find(r => String(r.id) === li.dataset.id); if (r) choose(x, r); });
    x.x.addEventListener("click", () => { unchoose(x); x.inp.value = ""; x.x.hidden = true; x.inp.focus(); });
  });
  async function setTo(g) { if (!g) return;
    if (!D.rows.length && !(await load(D, districts))) return;
    const d = D.rows.find(r => String(r.id) === String(g.district_id)); if (!d) return;
    D.val = d.id; D.inp.value = D.lab(d); D.x.hidden = false; reset(G);
    if (!(await load(B, () => blocks(g.district_id), g.block_id))) return;
    if (String(B.val) !== String(g.block_id)) return;
    if (!(await load(G, () => gpsOf(g.block_id, g.district_id), g.id))) return;
    state.gp = G.val != null ? +G.val : null; }
  load(D, districts).then(ok => { if (ok && init) setTo(init); });
  let st; S.addEventListener("input", () => { clearTimeout(st); st = setTimeout(async () => { const q = S.value.trim(); if (q.length < 2) { R.innerHTML = ""; return; }
    R.innerHTML = `<div class="empty">${t("loading")}</div>`;
    try { const r = uniq((await api("/api/pai/search?q=" + encodeURIComponent(q))).gps);
      R.innerHTML = r.map(x => `<button type="button" data-id="${esc(x.id)}">${esc(x.name)} <small>${esc(x.block)}, ${esc(x.district)}</small></button>`).join("") || `<div class="empty">${t("no_match")}</div>`; }
    catch (e) { R.innerHTML = `<div class="empty">${esc(e.message)}</div>`; } }, 250); });
  R.addEventListener("click", async e => { const b = e.target.closest("button[data-id]"); if (!b) return;
    try { const d = await api("/api/pai/gp/" + b.dataset.id); await setTo(d.gp); R.innerHTML = ""; S.value = ""; onPick(d.gp.id); } catch (err) { toast(err.message, true); } });
  return { get: () => state.gp, path: () => ({ district_id: D.val != null ? +D.val : null, block_id: B.val != null ? +B.val : null, gp_id: state.gp }), setTo };
}

// ------------------------------------------------------------------ router
let ME = null, VIEWGP = null;
const ROUTES = {
  login: { pub: true, render: pgLogin }, checkin: { pub: true, render: pgCheckin, nav: "n_checkin", icon: "check" },
  panchayat: { pub: true, render: pgPanchayat, nav: "n_panchayat", icon: "home2" },
  home: { render: pgHome, nav: "n_home", icon: "home" }, meetings: { render: pgMeetings, nav: "n_meetings", icon: "cal" },
  records: { render: pgRecords, nav: "n_records", icon: "doc" }, works: { render: pgWorks, nav: "n_works", icon: "build" },
  grievance: { render: pgGrievance, nav: "n_grievance", icon: "chat" }, health: { render: pgHealth, nav: "n_health", icon: "heart" },
  women: { render: pgWomen, nav: "n_women", icon: "women" },
  hrm: { render: pgHealthReports, nav: "n_hrm", icon: "pulse" },  // Health camps → My health reports (health_inapp.js)
  desk: { official: true, render: pgDesk, nav: "n_desk", icon: "desk" }, schemes: { pub: true, render: pgSchemes, nav: "n_schemes", icon: "gift" },
  admin: { admin: true, render: pgAdmin, nav: "n_admin", icon: "shield" }, app: { pub: true, render: pgApp, nav: "n_app", icon: "phone2" },
  account: { render: pgAccount, nav: "n_account", icon: "shield" }, verify: { pub: true, render: pgVerify, nav: "verify_title" },
  forgot: { pub: true, render: pgForgot, nav: "forgot_title" }, reset: { pub: true, render: pgReset, nav: "reset_title" },
};
// Fewer menu items: related pages are grouped under one menu entry and shown as tabs at the top of each page.
// Gram Sabha = meetings + meeting desk + attendance; Panchayat = PAI + resolutions & budget + works;
// Schemes & welfare = schemes + health camps + women + my health reports.
const GROUPS = { panchayat: ["panchayat", "records", "works"], meetings: ["meetings", "desk", "checkin"], schemes: ["schemes", "health", "hrm", "women"] };
const GROUP_NAV = { panchayat: "n_grp_panchayat", meetings: "n_meetings", schemes: "n_grp_welfare" };
const TAB_NAV = { meetings: "tab_meetings" };
const groupOf = n => Object.keys(GROUPS).find(g => GROUPS[g].includes(n)) || n;
const groupTabs = g => (GROUPS[g] || []).filter(allowed);
const NAV_IN = ["home", "panchayat", "meetings", "schemes", "grievance", "admin"];
const NAV_OUT = ["login", "checkin", "panchayat", "schemes", "app"];
const ICONS = { gift: '<rect x="3" y="8" width="18" height="13" rx="1"/><path d="M12 8v13M3 12h18M12 8c-2-4-6-4-6-1s6 1 6 1zm0 0c2-4 6-4 6-1s-6 1-6 1z"/>', home: '<path d="M3 11 12 4l9 7v9H3z"/>', home2: '<path d="M3 21h18M5 21V10l7-5 7 5v11M9 21v-6h6v6"/>', cal: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>', check: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="m8 12 3 3 5-6"/>', doc: '<path d="M6 3h9l4 4v14H6z"/><path d="M9 12h7M9 16h7"/>', build: '<path d="M2 20h20M5 20V8l7-4 7 4v12"/><path d="M9 20v-5h6v5"/>', chat: '<path d="M4 5h16v11H8l-4 4z"/>', heart: '<path d="M12 21s-8-5-8-11a5 5 0 0 1 8-3 5 5 0 0 1 8 3c0 6-8 11-8 11z"/>', women: '<circle cx="12" cy="8" r="4"/><path d="M12 12v9M9 18h6"/>', desk: '<path d="M3 7h18v10H3z"/><path d="M7 21h10M12 17v4"/>', phone: '<path d="M5 4h4l2 5-3 2a11 11 0 0 0 5 5l2-3 5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>', shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/>', phone2: '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>', login: '<path d="M15 3h4v18h-4M10 17l5-5-5-5M15 12H3"/>', pulse: '<path d="M3 12h4l2-5 4 10 2-5h6"/>' };
const ic = n => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[n] || ""}</svg>`;
function allowed(n) { const r = ROUTES[n]; if (!r) return false; if (r.pub) return true; if (!ME) return false; if (r.admin) return ME.role === "admin"; if (r.official) return ME.role !== "citizen"; if (r.citizen) return ME.role === "citizen"; return true; }
function go(n) { if (location.hash.split("?")[0] !== "#" + n || location.hash.includes("?")) location.hash = n; else render(); }
function current() { const h = location.hash.replace(/^#/, "").split("?")[0]; return ROUTES[h] ? h : (ME ? "home" : "login"); }
function buildNav() {
  const noApp = n => n !== "app" || !document.documentElement.classList.contains("installed");
  const list = (ME ? NAV_IN : NAV_OUT).filter(allowed).filter(noApp);
  const lbl = n => t(ME && GROUP_NAV[n] && groupTabs(n).length > 1 ? GROUP_NAV[n] : ROUTES[n].nav || "n_login");
  $("#navList").innerHTML = list.map(n => `<li><a href="${ROUTES[n].href || "#" + n}" data-r="${n}">${esc(lbl(n))}</a></li>`).join("");
  const mob = list;  // phones show the menu once, in the bottom bar (the top menu is hidden there)
  $("#bnav").style.gridTemplateColumns = `repeat(${mob.length},minmax(0,1fr))`;
  $("#bnav").innerHTML = mob.map(n => `<a href="#${n}" data-r="${n}">${ic(ROUTES[n].icon || "login")}<span>${esc(lbl(n))}</span></a>`).join("");
  $("#userBox").hidden = !ME;
  if (ME) { $("#uName").textContent = ME.name; $("#uRole").textContent = t("role_" + ME.role) + (ME.designation ? " · " + tv(ME.designation) : ""); $("#uGp").textContent = ME.gp ? ME.gp.name + ", " + ME.gp.block : t("no_gp"); }
}
// Phones: a long list of cards shows the first few, then a "Show more" button, so pages do not scroll for metres.
const PHONE = matchMedia("(max-width:640px)");
function phoneClamp(root) {
  if (!PHONE.matches || !root) return;
  for (const box of root.querySelectorAll("[data-clamp]")) {
    const n = +box.dataset.clamp, items = [...box.children].filter(e => !e.classList.contains("clampmore"));
    if (!n || items.length <= n + 1 || box.dataset.clamped) continue;
    box.dataset.clamped = 1;
    items.slice(n).forEach(e => e.hidden = true);
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn o clampmore"; b.textContent = t("show_more", { n: items.length - n });
    b.addEventListener("click", () => { items.forEach(e => e.hidden = false); b.remove(); });
    box.appendChild(b);
  }
}
let renderId = 0;
async function render() {
  const n = current();
  if (!allowed(n)) { go(ME ? "home" : "login"); return; }
  if ((n === "login" || n === "forgot") && ME) { go("home"); return; }
  buildNav();
  const grp = groupOf(n);
  $$("[data-r]").forEach(a => a.classList.toggle("on", a.dataset.r === n || (!!ME && a.dataset.r === grp)));
  const old = $("#view"), v = old.cloneNode(false), id = ++renderId;  // fresh node: drops the previous page's listeners
  old.replaceWith(v);
  v.innerHTML = `<div class="wrap band"><div class="empty">${t("loading")}</div></div>`;
  window.scrollTo(0, 0);
  const gated = ME && ME.needs_email_verification && !ROUTES[n].pub && n !== "account";
  try { if (gated) verifyGate(v); else await ROUTES[n].render(v, () => id === renderId); } catch (e) { if (id === renderId) v.innerHTML = `<div class="wrap band"><div class="msg show b">${esc(e.message)}</div></div>`; }
  bellLoad();
  if (id === renderId) { pageTabs(v, n); adminGpBar(v, n); phoneClamp(v); const ng = $("#ngpk", v); if (ng) picker(ng, setWorkingGp, null); }
  document.title = t(ROUTES[n].nav || "n_login") + " · " + t("brand_name");
  $("#main").focus({ preventScroll: true });
  codeWatch(); noticeWatch();
}

// ------------------------------------------------------------------ administrator: works on any panchayat. A bar on every
// panchayat page shows which one and lets the administrator switch in one step.
const GP_ROUTES = ["home", "meetings", "records", "works", "grievance", "health", "women", "desk", "schemes"];
async function setWorkingGp(id) {
  try { ME = (await api("/api/auth/me", { method: "PATCH", body: { gp_id: id } })).user; if (dlg.open) dlg.close(); NB.at = 0; SELMEET = null; store.set("sp_selmeet", null); toast(t("saved")); render(); } catch (e) { toast(e.message, true); }
}
function pageTabs(v, n) {  // the grouped pages as tabs at the top of the page
  if (!ME) return; const g = groupOf(n), list = groupTabs(g);
  if (list.length < 2) return; const w = $(".wrap", v); if (!w) return;
  const bar = document.createElement("nav"); bar.className = "ptabs gtabs"; bar.setAttribute("aria-label", t(GROUP_NAV[g] || ROUTES[n].nav));
  bar.innerHTML = list.map(x => `<a href="#${x}" class="${x === n ? "on" : ""}"${x === n ? ' aria-current="page"' : ""}>${ic(ROUTES[x].icon || "doc")}${esc(t(TAB_NAV[x] || ROUTES[x].nav))}</a>`).join("");
  w.prepend(bar);
}
function adminGpBar(v, n) {
  if (!ME || ME.role !== "admin" || !ME.gp || !GP_ROUTES.includes(n)) return;
  const bar = document.createElement("div"); bar.className = "admbar";
  bar.innerHTML = `<div class="wrap"><span>${ic("shield")}<span>${t("adm_working")}: <b>${esc(ME.gp.name + ", " + ME.gp.block + ", " + ME.gp.district)}</b></span></span><button class="btn o sm" type="button">${t("adm_change_gp")}</button></div>`;
  v.prepend(bar);
  $("button", bar).addEventListener("click", () => { const b = openDlg(t("adm_change_gp"), `<p class="hint">${t("working_gp_hint")}</p><div id="apk"></div>`);
    picker($("#apk", b), setWorkingGp, { id: ME.gp.id, block_id: ME.gp.block_id, district_id: ME.gp.district_id }); });
}

// ------------------------------------------------------------------ notices: a banner when someone opens the site
// (upcoming event / new notice from their Panchayat). Closing one hides it on this device.
let NB = { at: 0, list: [], uid: null };
// ------------------------------------------------------------------ the bell: all alerts for this account, with an unread count
const BELL = { at: 0, uid: null, list: [], unread: 0 };
const AL_ICON = { note: "📮", grievance_deleted: "📮", grievance_update: "💬", grievance_new: "📝", grievance_reply: "💬", meeting: "📅", meeting_live: "🔴",
  camp: "🩺", notice: "📢", health_medicine: "💊", health_test: "🧪", health_appointment: "👩‍⚕️", health_reminder: "⏰" };
function alTitle(x) {
  if (x.kind === "grievance_deleted") return t("note_grv_removed", { r: esc(x.ref), s: ut(x.title) });
  if (/^grievance_/.test(x.kind)) return t("al_" + x.kind, { r: esc(x.ref) });
  if (x.kind === "note") return ut(x.title);
  return t("al_" + x.kind);
}
function alBody(x) {
  if (x.kind === "grievance_deleted") return t("note_reason") + ": " + ut(x.body);
  if (/^grievance_/.test(x.kind)) return ut(x.title) + (x.body ? " · " + ut(x.body.slice(0, 160)) : "");
  if (x.kind === "note") return ut((x.body || "").slice(0, 200));
  if (/^health_/.test(x.kind)) return "";
  return ut(x.title) + (x.body && x.kind !== "notice" ? " · " + ut(x.body) : x.body ? "<br>" + ut(x.body.slice(0, 200)) + (x.body.length > 200 ? "…" : "") : "");
}
function bellShow() {
  const b = $("#bellBtn"), n = $("#bellN"); if (!b) return;
  b.hidden = !ME;
  const lbl = BELL.unread ? t("bell_aria", { n: BELL.unread }) : t("bell_title");
  b.setAttribute("aria-label", lbl); b.title = lbl;
  n.hidden = !BELL.unread; n.textContent = BELL.unread > 99 ? "99+" : BELL.unread;
}
async function bellLoad(force) {
  if (!ME || ME.needs_email_verification) { BELL.unread = 0; bellShow(); return; }
  if (!force && BELL.uid === ME.id && Date.now() - BELL.at < 60000) { bellShow(); return; }
  try {
    const d = await api("/api/me/alerts");
    const before = BELL.uid === ME.id ? BELL.unread : d.unread;
    Object.assign(BELL, { list: d.alerts, unread: d.unread, at: Date.now(), uid: ME.id });
    if (d.unread > before) { const b = $("#bellBtn"); b.classList.remove("ring"); void b.offsetWidth; b.classList.add("ring"); }
    if (d.alerts.some(x => x.read && x.notice) && $("#ntBanner")) noticeWatch();
  } catch (e) {}
  bellShow();
}
async function bellRead(keys, all) {
  const ks = all ? BELL.list.filter(x => !x.read).map(x => x.key) : keys;
  BELL.list.forEach(x => { if (all || ks.includes(x.key)) x.read = true; });
  BELL.unread = BELL.list.filter(x => !x.read).length; bellShow();
  const seen = store.get("sp_nseen", []), ids = BELL.list.filter(x => x.notice && ks.includes(x.key)).map(x => x.notice);  // the banner hides them too
  if (ids.length) store.set("sp_nseen", seen.concat(ids).slice(-300));
  NB.nat = 0;
  try { await api("/api/me/alerts/read", { method: "POST", body: all ? { all: true } : { keys: ks } }); } catch (e) {}
  noticeWatch();
}
function bellPanel() {
  const now = Date.now() / 1000;
  const draw = () => {
    const box = $("#dlgB");
    box.innerHTML = `<div class="alhead"><span class="muted">${BELL.unread ? t("bell_unread", { n: BELL.unread }) : ""}</span>${BELL.unread ? `<button class="btn o sm" id="alAll" type="button">${t("bell_mark_all")}</button>` : ""}</div>
      ${BELL.list.length ? `<ul class="allist">${BELL.list.map(x => `<li class="${x.read ? "" : "unread"}" tabindex="0" data-k="${esc(x.key)}"><span class="ali" aria-hidden="true">${AL_ICON[x.kind] || "🔔"}</span>
        <div class="alt"><b>${alTitle(x)}</b>${alBody(x) ? `<p>${alBody(x)}</p>` : ""}<small>${x.event_at && x.event_at > now - 3600 ? "🕑 " + esc(fDT(x.event_at)) : esc(fDT(x.at))}${x.by ? " · " + esc(x.by) : ""}</small></div><span class="dot" aria-hidden="true"></span></li>`).join("")}</ul>` : empty(t("bell_empty"))}`;
    const all = $("#alAll", box); if (all) all.addEventListener("click", async () => { await bellRead([], true); draw(); });
  };
  openDlg(t("bell_title"), "");
  draw();
  const box = $("#dlgB");
  const open = async li => {
    const x = BELL.list.find(y => y.key === li.dataset.k); if (!x) return;
    if (!x.read) bellRead([x.key]);
    if (x.ref && /^grievance_(update|new|reply)$/.test(x.kind)) { SELGRV = x.ref; store.set("sp_selgrv", x.ref); dlg.close(); go("grievance"); return; }
    if (x.link) { dlg.close(); go(x.link.replace("#", "").split("?")[0]); return; }
    draw();
  };
  box.onclick = e => { const li = e.target.closest(".allist li"); if (li) open(li); };
  box.onkeydown = e => { const li = e.target.closest(".allist li"); if (li && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); open(li); } };
}
$("#bellBtn").addEventListener("click", async () => { await bellLoad(true); bellPanel(); });
setInterval(() => { if (document.visibilityState === "visible") bellLoad(); }, 120000);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") bellLoad(); });

async function noticeWatch() {
  if (!ME || !ME.gp || ME.needs_email_verification) { const b = $("#ntBanner"); if (b) b.remove(); return; }
  if (Date.now() - NB.at > 120000 || NB.uid !== ME.id + ":" + ME.gp.id) {
    try { NB.list = (await api("/api/notices/active")).notices; NB.at = Date.now(); NB.uid = ME.id + ":" + ME.gp.id; } catch (e) { return; }
  }
  if (Date.now() - (NB.nat || 0) > 120000 || NB.nuid !== ME.id) {  // personal notices (e.g. "your grievance was removed")
    try { NB.notes = (await api("/api/me/notes")).notes.filter(x => !x.read_at); NB.nat = Date.now(); NB.nuid = ME.id; } catch (e) { NB.notes = NB.notes || []; }
  }
  const seen = store.get("sp_nseen", []), now = Date.now() / 1000;
  const mine = (NB.notes || []).map(x => x.kind === "grievance_deleted"
    ? { id: "u" + x.id, note: x.id, title: t("note_grv_removed", { r: x.ref, s: x.title }), body: t("note_reason") + ": " + x.body, created_at: x.created_at }
    : { id: "u" + x.id, note: x.id, title: x.title, body: x.body, created_at: x.created_at });
  const readA = new Set(BELL.list.filter(x => x.read && x.notice).map(x => x.notice));  // read on the bell, on any device
  const list = mine.concat(NB.list.filter(x => !seen.includes(x.id) && !readA.has(x.id)));
  let box = $("#ntBanner");
  if (!list.length) { if (box) box.remove(); return; }
  if (!box) { box = document.createElement("section"); box.id = "ntBanner"; box.className = "ntb"; box.setAttribute("role", "status"); const nv = $("nav.main"); nv.after(box); }
  box.setAttribute("aria-label", t("notices"));
  box.innerHTML = `<div class="wrap">${list.slice(0, 3).map(x => `<div class="ntb-i"><span class="ntb-k">${x.note ? "📮 " + t("nb_for_you") : x.event_at && x.event_at > now ? "📅 " + t("nb_upcoming") : "🔔 " + t("nb_new")}</span>
    <div class="ntb-b"><b>${ut(x.title)}</b>${x.event_at ? ` · <span class="nw">${esc(fDT(x.event_at))}</span>` : ""}${x.body ? `<br><small>${ut(x.body.slice(0, 260))}${x.body.length > 260 ? "…" : ""}</small>` : ""}<br><small class="muted">${esc([x.by_name, x.by_designation ? tv(x.by_designation) : ""].filter(Boolean).join(", "))}${x.by_name ? " · " : ""}${esc(fDT(x.created_at))}</small></div>
    <button class="ntb-x" type="button" data-id="${x.id}" aria-label="${esc(t("nb_dismiss"))}" title="${esc(t("nb_dismiss"))}">×</button></div>`).join("")}${list.length > 3 ? `<a class="ntb-more" href="#home">${t("nb_more", { n: list.length - 3 })}</a>` : ""}</div>`;
  box.onclick = async e => { const b = e.target.closest(".ntb-x"); if (!b) return;
    if (String(b.dataset.id).startsWith("u")) { const id = +b.dataset.id.slice(1); NB.notes = (NB.notes || []).filter(x => x.id !== id); try { await api(`/api/me/notes/${id}/read`, { method: "POST" }); } catch (err) {} }
    else { store.set("sp_nseen", seen.concat(+b.dataset.id).slice(-300)); api("/api/me/alerts/read", { method: "POST", body: { keys: ["a:" + b.dataset.id] } }).catch(() => {}); }
    BELL.at = 0; bellLoad(); noticeWatch(); };
}

// ------------------------------------------------------------------ big attendance code: opens by itself on officials' and
// administrators' screens when a meeting starts. Citizens never see it; they type the code shown in the hall.
let CW = { timer: null, tick: null, data: null, busy: false };
const fmtCode = c => c.slice(0, 3) + " " + c.slice(3);
function dropBigCode() { const b = $("#bigCode"); if (b) b.parentNode.removeChild(b); clearInterval(CW.tick); }
function codeWatch() {
  const on = ME && (ME.role === "official" || ME.role === "admin") && !(ME.needs_email_verification);
  if (!on) { clearTimeout(CW.timer); CW.timer = null; CW.data = null; dropBigCode(); return; }
  if (!CW.timer && !CW.busy) codePoll(); else if (CW.data) drawBigCode();  // redraw in the language now chosen
}
async function codePoll() {
  clearTimeout(CW.timer); CW.timer = null; CW.busy = true;
  let wait = 60;
  try {
    const d = await api("/api/live-codes"); CW.data = d; CW.at = Date.now() / 1000; drawBigCode();
    if (d.meetings.length) wait = Math.min(60, Math.max(2, d.meetings[0].expires_in + 1));
    else if (d.next_start) wait = Math.min(60, Math.max(1, d.next_start - Date.now() / 1000 + 1));
  } catch (e) { wait = 60; }
  CW.busy = false;
  if (ME && ME.role !== "citizen") CW.timer = setTimeout(codePoll, wait * 1000); else dropBigCode();
}
function drawBigCode() {
  const d = CW.data, ms = d ? d.meetings.slice(0, 3) : [];  // newest first; more than three at once is unusual
  let box = $("#bigCode");
  if (!ms.length || !ME || ME.role === "citizen") { dropBigCode(); return; }
  const hidden = store.get("sp_bigcode_min", []);
  const keys = ms.map(m => m.id + ":" + Math.floor(m.starts_at));
  const mini = keys.every(k => hidden.includes(k));
  if (!box) { box = document.createElement("section"); box.id = "bigCode"; box.setAttribute("aria-live", "polite"); const hd = $("header.top"); if (hd) hd.after(box); else document.body.insertBefore(box, document.body.firstChild); }
  box.className = mini ? "bigcode mini" : "bigcode";
  box.setAttribute("aria-label", t("bc_title"));
  box.innerHTML = mini
    ? `<button type="button" class="bc-pill" id="bcOpen">${ic("check")}<span>${t("bc_code")}</span><b>${esc(fmtCode(ms[0].code))}</b></button>`
    : `<div class="bc-in"><div class="bc-head"><span class="bc-live">● ${t("bc_live")}</span><span class="bc-act"><button type="button" class="btn o sm" id="bcFull">${t("bc_full")}</button> <button type="button" class="btn o sm" id="bcMin">${t("bc_min")}</button></span></div>
      ${ms.map((m, i) => `<div class="bc-m${i ? " sm" : ""}"><h2>${esc(mT(m))}</h2><p class="bc-sub">${esc([m.gp_name, m.block, m.venue].filter(Boolean).join(" · "))}</p><p class="bc-lbl">${t("bc_tell")}</p><div class="bc-code" data-m="${m.id}">${esc(fmtCode(m.code))}</div><div class="bar"><i class="bc-bar"></i></div><p class="bc-left"><span class="bc-t"></span> · ${t("checkins")}: <b>${m.checkins}</b></p></div>`).join("")}
      <p class="bc-note">${t("bc_note")}</p></div>`;
  const upd = () => { const left = Math.max(0, Math.round(ms[0].expires_in - (Date.now() / 1000 - CW.at)));
    $$(".bc-t", box).forEach(e => e.textContent = t("changes_in", { t: Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0") }));
    $$(".bc-bar", box).forEach(e => e.style.width = (100 * left / (CW.data.window_seconds || 900)) + "%");
    if (left <= 0 && !CW.busy) codePoll(); };
  clearInterval(CW.tick); upd(); CW.tick = setInterval(() => { if (!document.body.contains(box)) { clearInterval(CW.tick); return; } upd(); }, 1000);
  const o = $("#bcOpen", box); if (o) o.addEventListener("click", () => { store.set("sp_bigcode_min", hidden.filter(k => !keys.includes(k))); drawBigCode(); });
  const mn = $("#bcMin", box); if (mn) mn.addEventListener("click", () => { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); store.set("sp_bigcode_min", hidden.concat(keys).slice(-40)); drawBigCode(); });
  const fu = $("#bcFull", box); if (fu) fu.addEventListener("click", () => { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); else if (box.requestFullscreen) box.requestFullscreen().catch(() => {}); });
}
window.addEventListener("hashchange", render);
const page = (title, sub, body, actions = "") => `<section class="band"><div class="wrap"><div class="phead"><div><h1>${title && title.ut !== undefined ? ut(title.ut) : esc(title)}</h1>${sub ? `<p class="sub">${esc(sub)}</p>` : ""}</div>${actions}</div>${body}</div></section>`;
const needGp = () => page(t((ROUTES[current()] && ROUTES[current()].nav) || "n_home"), "", ME && ME.role === "admin"
  ? `<div class="card"><h3>${t("adm_pick_title")}</h3><p class="hint">${t("adm_pick_hint")}</p><div id="ngpk"></div></div>`
  : `<div class="card"><p>${t("need_gp")}</p><a class="btn p" href="#panchayat">${t("choose_gp")}</a></div>`);

// ------------------------------------------------------------------ login (two portals)
async function pgLogin(v) {
  const portal = store.get("sp_portal", "citizen");
  v.innerHTML = `<section class="auth"><div class="wrap auth-grid">
    <div class="intro"><div class="brand2"><img src="icon.svg" alt=""><div>${LANG === "ta" ? "" : "<span>மெய்க்குரல் சபா</span>"}<b>${t("brand_name")}</b></div></div>
      <h1>${t("auth_title")}</h1><p>${t("auth_sub")}</p>
      <div class="cta"><a class="btn s" href="#checkin">${ic("check")}${t("n_checkin")}</a><a class="btn o light" href="#panchayat">${ic("home2")}${t("pai_explore")}</a></div></div>
    <div class="panel">
      <div class="tabs big" role="tablist"><button role="tab" data-p="citizen" aria-selected="${portal === "citizen"}">${ic("women")}${t("portal_citizen")}</button><button role="tab" data-p="official" aria-selected="${portal === "official"}">${ic("shield")}${t("portal_official")}</button><button role="tab" data-p="admin" aria-selected="${portal === "admin"}">${ic("desk")}${t("portal_admin")}</button></div>
      <div id="authBody"></div></div></div></section>`;
  const body = $("#authBody");
  const draw = p => {
    store.set("sp_portal", p); $$(".tabs.big button", v).forEach(b => b.setAttribute("aria-selected", b.dataset.p === p));
    if (p === "official" || p === "admin") {
      body.innerHTML = `<form id="lf" class="pad" autocomplete="on"><p class="hint">${t(p === "admin" ? "admin_note" : "official_note")}</p>${loginFields()}<button class="btn p wide">${t(p === "admin" ? "sign_in_admin" : "sign_in_official")}</button><div class="msg" id="lm" role="alert"></div></form>`;
      bindLogin(p);
    } else {
      body.innerHTML = `<div class="tabs"><button data-c="in" aria-selected="true">${t("sign_in")}</button><button data-c="up" aria-selected="false">${t("create_account")}</button></div><div id="cb"></div>`;
      const cb = $("#cb"), sub = c => { $$("[data-c]", body).forEach(b => b.setAttribute("aria-selected", b.dataset.c === c)); c === "in" ? signIn() : signUp(); };
      const signIn = () => { cb.innerHTML = `<form id="lf" class="pad" autocomplete="on">${loginFields()}<button class="btn p wide">${t("sign_in")}</button><div class="msg" id="lm" role="alert"></div></form>`; bindLogin("citizen"); };
      const signUp = () => {
        cb.innerHTML = `<form id="rf" class="pad" novalidate><label for="rn">${t("full_name")}</label><input id="rn" autocomplete="name" maxlength="80">
          <label for="rm">${t("mobile")}</label><input id="rm" type="tel" inputmode="numeric" maxlength="10" autocomplete="username">
          <label for="re">${t("email")} <small class="muted">(${t("optional")})</small></label><input id="re" type="email" maxlength="254" autocomplete="email"><div class="hint">${t("email_why")}</div>
          <label>${t("gender")}</label>${genderRadios("rg")}
          <h3 class="mt">${t("your_village")}</h3><div id="rp"></div>
          <label for="rw">${t("ward")}</label><input id="rw" maxlength="20">
          <label for="rpw">${t("password")}</label>${pwInput("rpw", "new-password")}<div class="hint">${t("pw_rule")}</div>
          <label for="rpw2">${t("confirm_password")}</label><input id="rpw2" type="password" autocomplete="new-password">
          <button class="btn p wide mt">${t("create_account")}</button><div class="msg" id="rmsg" role="alert"></div></form>`;
        const pk = picker($("#rp"), () => {});
        bindEyes(cb);
        $("#rf").addEventListener("submit", e => { e.preventDefault(); const m = $("#rmsg"), b = { name: $("#rn").value.trim(), mobile: $("#rm").value.trim(), gender: (cb.querySelector("input[name=rg]:checked") || {}).value, ward: $("#rw").value.trim(), gp_id: pk.get(), district_id: pk.path().district_id, block_id: pk.path().block_id, password: $("#rpw").value, email: $("#re").value.trim() || null };
          if (b.name.length < 2) return say(m, false, t("v_name")); if (!MOB.test(b.mobile)) return say(m, false, t("v_mobile")); if (!b.gender) return say(m, false, t("v_gender"));
          if (b.email && !EMAIL.test(b.email)) return say(m, false, t("v_email"));
          if (!b.gp_id) return say(m, false, t("v_village")); if (b.password.length < 8 || !/[A-Za-z]/.test(b.password) || !/\d/.test(b.password)) return say(m, false, t("pw_rule"));
          if (b.password !== $("#rpw2").value) return say(m, false, t("v_pw_match"));
          busy(e.target, async () => { try { const r = await api("/api/auth/register", { method: "POST", body: b }); ME = r.user; toast(t("welcome")); go("home"); } catch (err) { say(m, false, esc(err.message)); } }); });
      };
      $$("[data-c]", body).forEach(b => b.addEventListener("click", () => sub(b.dataset.c))); signIn();
    }
  };
  const loginFields = () => `<label for="lm1">${t("mobile_or_email")}</label><input id="lm1" type="text" inputmode="email" maxlength="254" autocomplete="username" autocapitalize="off" spellcheck="false"><label for="lp1">${t("password")}</label>${pwInput("lp1", "current-password")}<p class="right"><a href="#forgot">${t("forgot_password")}</a></p>`;
  const bindLogin = portal => { bindEyes(body); $("#lf").addEventListener("submit", e => { e.preventDefault(); const m = $("#lm"), mob = $("#lm1").value.trim(), pw = $("#lp1").value;
    if (!MOB.test(mob) && !EMAIL.test(mob)) return say(m, false, t("v_mobile_or_email")); if (!pw) return say(m, false, t("v_password"));
    busy(e.target, async () => { try { ME = (await api("/api/auth/login", { method: "POST", body: { mobile: mob, password: pw, portal } })).user; go("home"); if (ME.must_change_pw) setTimeout(() => pwDialog(true), 300); } catch (err) { say(m, false, esc(err.message)); } }); }); };
  $$(".tabs.big button", v).forEach(b => b.addEventListener("click", () => draw(b.dataset.p)));
  draw(portal);
}
const pwInput = (id, ac) => `<div class="pwrap"><input id="${id}" type="password" autocomplete="${ac}"><button type="button" class="eye">${t("show")}</button></div>`;
const genderRadios = n => `<div class="seg" role="radiogroup">${["female", "male", "other"].map(g => `<label><input type="radio" name="${n}" value="${g}"> ${t("g_" + g)}</label>`).join("")}</div>`;
function bindEyes(r) { $$(".eye", r).forEach(b => b.addEventListener("click", () => { const i = b.previousElementSibling, s = i.type === "password"; i.type = s ? "text" : "password"; b.textContent = s ? t("hide") : t("show"); })); }
function pwDialog(forced) {
  const b = openDlg(t("change_password"), `${forced ? `<p class="msg show b">${t("must_change")}</p>` : ""}<form id="pwf"><label for="pw1">${t("current_password")}</label><input id="pw1" type="password" autocomplete="current-password"><label for="pw2">${t("new_password")}</label><input id="pw2" type="password" autocomplete="new-password"><div class="hint">${t("pw_rule")}</div><button class="btn p wide mt">${t("change_password")}</button><div class="msg" id="pwm"></div></form>`);
  $("#pwf", b).addEventListener("submit", e => { e.preventDefault(); busy(e.target, async () => { try { await api("/api/auth/password", { method: "POST", body: { current: $("#pw1").value, new: $("#pw2").value } }); ME.must_change_pw = false; dlg.close(); toast(t("pw_changed")); } catch (err) { say($("#pwm"), false, esc(err.message)); } }); });
}
$("#pwBtn").addEventListener("click", () => go("account"));
$("#logoutBtn").addEventListener("click", async () => { try { await api("/api/auth/logout", { method: "POST" }); } catch (e) {}
  try { if (navigator.serviceWorker && navigator.serviceWorker.controller) navigator.serviceWorker.controller.postMessage("clear-api"); await caches.delete("msabha-api"); } catch (e) {} ME = null; SELMEET = SELGRV = null; store.set("sp_selmeet", null); store.set("sp_selgrv", null); codeWatch(); go("login"); });

// ------------------------------------------------------------------ account: verification, password reset, settings
let AUTHCFG = null;
async function authCfg() { if (!AUTHCFG) { try { AUTHCFG = await api("/api/auth/config"); } catch (e) { AUTHCFG = { email: false }; } } return AUTHCFG; }
const hashParam = k => new URLSearchParams((location.hash.split("?")[1] || "")).get(k);
const EMAIL = /^[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$/;
const pwOk = p => p.length >= 8 && /[A-Za-z]/.test(p) && /\d/.test(p);

async function pgVerify(v) {
  v.innerHTML = page(t("verify_title"), "", `<div class="card"><div class="msg show" id="vm">${t("loading")}</div></div>`);
  const tok = hashParam("token"), m = $("#vm");
  if (!tok) return say(m, false, t("link_invalid"));
  try { const r = await api("/api/auth/email/verify", { method: "POST", body: { token: tok } });
    if (ME) ME = (await api("/api/auth/me")).user;
    say(m, true, esc(t("verified_ok", { e: r.email })) + ` <a class="btn p sm" href="#${ME ? "home" : "login"}">${t("continue")}</a>`); }
  catch (e) { say(m, false, esc(e.message)); }
}

async function pgForgot(v) {
  const cfg = await authCfg();
  const smsBox = cfg.sms ? `<div class="card"><h3>${t("forgot_by_sms")}</h3><form id="fsf" novalidate><label for="fpm">${t("mobile")}</label><input id="fpm" inputmode="numeric" maxlength="10" autocomplete="tel-national">
    <button class="btn p wide mt">${t("send_code")}</button><div class="msg" id="fsmm" role="alert"></div></form></div>` : "";
  const codeBox = `<div class="card narrow mt fcbox" id="fcbox" hidden><form id="fcf" novalidate><label for="fcc">${t("reset_code")}</label><input id="fcc" inputmode="numeric" maxlength="6" autocomplete="one-time-code">
    <label for="fc1">${t("new_password")}</label>${pwInput("fc1", "new-password")}<div class="hint">${t("pw_rule")}</div><label for="fc2">${t("confirm_password")}</label><input id="fc2" type="password" autocomplete="new-password">
    <button class="btn p wide mt">${t("save_password")}</button><div class="msg" id="fcm" role="alert"></div></form></div>`;
  v.innerHTML = page(t("forgot_title"), t("forgot_sub"), `<div class="${cfg.sms ? "g2 fpg" : ""}"><div class="card${cfg.sms ? "" : " narrow"}">${cfg.sms ? `<h3>${t("forgot_by_email")}</h3>` : ""}<form id="ff" novalidate><label for="fe">${t("email")}</label><input id="fe" type="email" autocomplete="email" maxlength="254">
    <button class="btn p wide mt">${t("send_reset")}</button><div class="msg" id="fm" role="alert"></div></form>
    ${cfg.email ? "" : `<p class="msg show w">${t("email_off")}</p>`}${cfg.sms ? "" : `<p class="hint mt">${t("forgot_mobile_only")}</p>`}<a href="#login">← ${t("sign_in")}</a></div>${smsBox}</div>${codeBox}`);
  $("#ff").addEventListener("submit", e => { e.preventDefault(); const m = $("#fm"), em = $("#fe").value.trim();
    if (!EMAIL.test(em)) return say(m, false, t("v_email"));
    busy(e.target, async () => { try { await api("/api/auth/password/forgot", { method: "POST", body: { email: em } }); say(m, true, esc(t("reset_code_sent"))); who = { email: em }; $("#fcbox").hidden = false; $("#fcc").focus(); } catch (err) { say(m, false, esc(err.message)); } }); });
  bindEyes(v);
  let who = {};
  if (cfg.sms) $("#fsf").addEventListener("submit", e => { e.preventDefault(); const m = $("#fsmm"); const mob = $("#fpm").value.trim();
    if (!MOB.test(mob)) return say(m, false, t("v_mobile"));
    busy(e.target, async () => { try { await api("/api/auth/password/forgot-sms", { method: "POST", body: { mobile: mob } }); say(m, true, esc(t("code_sent"))); who = { mobile: mob }; $("#fcbox").hidden = false; $("#fcc").focus(); } catch (err) { say(m, false, esc(err.message)); } }); });
  $("#fcf").addEventListener("submit", e => { e.preventDefault(); const m = $("#fcm"), code = $("#fcc").value.trim(), p1 = $("#fc1").value;
    if (!/^\d{6}$/.test(code)) return say(m, false, t("v_code"));
    if (!pwOk(p1)) return say(m, false, t("pw_rule")); if (p1 !== $("#fc2").value) return say(m, false, t("v_pw_match"));
    busy(e.target, async () => { try { await api("/api/auth/password/reset-otp", { method: "POST", body: { ...who, code, password: p1 } }); ME = null; e.target.innerHTML = `<p class="msg show ok">${t("reset_done")}</p><a class="btn p" href="#login">${t("sign_in")}</a>`; } catch (err) { say(m, false, esc(err.message)); } }); });
}

async function pgReset(v) {
  const tok = hashParam("token");
  v.innerHTML = page(t("reset_title"), "", `<div class="card narrow">${tok ? `<form id="rsf" novalidate><label for="rs1">${t("new_password")}</label>${pwInput("rs1", "new-password")}<div class="hint">${t("pw_rule")}</div>
    <label for="rs2">${t("confirm_password")}</label><input id="rs2" type="password" autocomplete="new-password"><button class="btn p wide mt">${t("save_password")}</button><div class="msg" id="rsm" role="alert"></div></form>` : `<p class="msg show b">${t("link_invalid")}</p>`}</div>`);
  if (!tok) return;
  bindEyes(v);
  $("#rsf").addEventListener("submit", e => { e.preventDefault(); const m = $("#rsm"), p1 = $("#rs1").value;
    if (!pwOk(p1)) return say(m, false, t("pw_rule")); if (p1 !== $("#rs2").value) return say(m, false, t("v_pw_match"));
    busy(e.target, async () => { try { await api("/api/auth/password/reset", { method: "POST", body: { token: tok, password: p1 } }); ME = null; e.target.innerHTML = `<p class="msg show ok">${t("reset_done")}</p><a class="btn p" href="#login">${t("sign_in")}</a>`; } catch (err) { say(m, false, esc(err.message)); } }); });
}

function verifyGate(v) {
  v.innerHTML = page(t("verify_needed"), "", `<div class="card narrow"><p>${t("verify_needed_sub", { e: esc(ME.email || "") })}</p>
    <button class="btn p" id="rsnd">${t("resend_email")}</button> <a class="btn o" href="#account">${t("n_account")}</a><div class="msg" id="vgm" role="alert"></div></div>`);
  $("#rsnd").addEventListener("click", e => busy(e.target, async () => { try { await api("/api/auth/email/resend", { method: "POST" }); say($("#vgm"), true, t("email_resent")); } catch (err) { say($("#vgm"), false, esc(err.message)); } }));
}

async function pgAccount(v) {
  const cfg = await authCfg();
  ME = (await api("/api/auth/me")).user;
  const u = ME, cit = u.role === "citizen";
  const [ses, hist] = await Promise.all([api("/api/auth/sessions"), cit ? api("/api/auth/panchayat-history") : Promise.resolve({ history: [] })]);
  const emailState = !u.email ? `<span class="pill w">${t("email_none")}</span>` : u.email_verified ? `<span class="pill ok">${t("email_verified")}</span>` : `<span class="pill w">${t("email_unverified")}</span>`;
  v.innerHTML = page(t("n_account"), t("account_sub"), `<div class="g2">
    <div class="card"><h3>${t("account_info")}</h3><dl class="kv"><dt>${t("full_name")}</dt><dd>${esc(u.name)}</dd><dt>${t("mobile")}</dt><dd>${esc(u.mobile)}</dd>
      <dt>${t("email")}</dt><dd>${esc(u.email || "")} ${emailState}</dd><dt>${t("role")}</dt><dd>${esc(t("role_" + u.role))}${u.designation ? " · " + esc(tv(u.designation)) : ""}</dd>
      <dt>${t("village_panchayat")}</dt><dd>${u.gp ? esc(u.gp.name + ", " + u.gp.block + ", " + u.gp.district) : t("no_gp")}</dd></dl></div>
    <div class="card"><h3>${t("email")}</h3>${!cfg.email ? `<p class="msg show w">${t("email_off")}</p>` : ""}
      ${u.email && !u.email_verified && cfg.email ? `<p class="hint">${t("verify_optional", { e: esc(u.email) })}</p><button class="btn o sm" id="rsnd">${t("verify_my_email")}</button>` : ""}
      ${`<form id="ef" class="mt" novalidate><label for="ee">${t(u.email ? "new_email" : "add_email")}</label><input id="ee" type="email" maxlength="254" autocomplete="email">
        <label for="ep">${t("current_password")}</label><input id="ep" type="password" autocomplete="current-password"><button class="btn p sm mt" ${cfg.email ? "" : "disabled"}>${t("send_confirmation")}</button></form>`}
      <div class="msg" id="em" role="alert"></div></div>
    <div class="card"><h3>${t("password")}</h3><button class="btn p sm" id="cpw">${t("change_password")}</button></div>
   </div>
   ${cit ? `<div class="card mt"><h3>${t("my_panchayat")}</h3><p class="hint">${t("my_panchayat_sub")}</p><div id="apk"></div><label for="aw">${t("ward")}</label><input id="aw" maxlength="20" value="${esc(u.ward || "")}">
     <button class="btn p sm mt" id="asv">${t("save")}</button><div class="msg" id="am" role="alert"></div>
     ${hist.history.length > 1 ? `<h4 class="mt">${t("panchayat_history")}</h4><ul class="plain">${hist.history.map(h => `<li>${esc(h.name || "")}, ${esc(h.block || "")} · ${fDate(h.from_at)} – ${h.to_at ? fDate(h.to_at) : t("now")}</li>`).join("")}</ul>` : ""}</div>` : ""}
   <div class="card mt"><h3>${t("sessions")}</h3><ul class="plain">${ses.sessions.map(s => `<li><b>${esc(s.device.split(")")[0].split("(")[1] || s.device || "")}</b> <small class="muted">${esc(s.ip || "")} · ${fDT(s.created_at)}</small> ${s.current ? `<span class="pill ok">${t("this_device")}</span>` : `<button class="btn o sm" data-sid="${esc(s.id)}">${t("sign_out")}</button>`}</li>`).join("")}</ul>
     ${ses.sessions.length > 1 ? `<button class="btn o sm" id="rvo">${t("sign_out_others")}</button>` : ""}</div>
   ${cit ? `<div class="card mt danger"><h3>${t("delete_account")}</h3><p class="hint">${t("delete_sub")}</p><form id="df" novalidate><label for="dp">${t("current_password")}</label><input id="dp" type="password" autocomplete="current-password">
     <label for="dc">${t("type_delete")}</label><input id="dc" maxlength="10" autocomplete="off"><button class="btn sm mt bad">${t("delete_account")}</button><div class="msg" id="dm" role="alert"></div></form></div>` : ""}`);
  const rs = $("#rsnd"); if (rs) rs.addEventListener("click", e => busy(e.target, async () => { try { await api("/api/auth/email/resend", { method: "POST" }); say($("#em"), true, t("verify_sent", { e: esc(ME.email || "") })); } catch (err) { say($("#em"), false, esc(err.message)); } }));
  const ef = $("#ef"); if (ef) ef.addEventListener("submit", e => { e.preventDefault(); const em = $("#ee").value.trim(); if (!EMAIL.test(em)) return say($("#em"), false, t("v_email"));
    busy(e.target, async () => { try { await api("/api/auth/email/change", { method: "POST", body: { email: em, password: ($("#ep") || {}).value } }); say($("#em"), true, esc(t("email_change_sent", { e: em }))); } catch (err) { say($("#em"), false, esc(err.message)); } }); });
  const cp = $("#cpw"); if (cp) cp.addEventListener("click", () => pwDialog(false));
  $$("[data-sid]", v).forEach(b => b.addEventListener("click", () => busy(b, async () => { try { await api("/api/auth/sessions/" + b.dataset.sid, { method: "DELETE" }); render(); } catch (err) { toast(err.message, true); } })));
  const ro = $("#rvo"); if (ro) ro.addEventListener("click", e => busy(e.target, async () => { try { const r = await api("/api/auth/sessions/revoke-others", { method: "POST" }); toast(t("signed_out_n", { n: r.signed_out })); render(); } catch (err) { toast(err.message, true); } }));
  if (cit) {
    const pk = picker($("#apk"), () => {}, u.gp ? { id: u.gp.id, block_id: u.gp.block_id, district_id: u.gp.district_id } : null);
    $("#asv").addEventListener("click", e => { const id = pk.get(); if (!id) return say($("#am"), false, t("v_village"));
      busy(e.target, async () => { try { ME = (await api("/api/auth/me", { method: "PATCH", body: { gp_id: id, ward: $("#aw").value.trim() } })).user; toast(t("saved")); render(); } catch (err) { say($("#am"), false, esc(err.message)); } }); });
    $("#df").addEventListener("submit", e => { e.preventDefault(); if ($("#dc").value.trim() !== "DELETE") return say($("#dm"), false, t("type_delete"));
      busy(e.target, async () => { try { await api("/api/auth/delete", { method: "POST", body: { password: ($("#dp") || {}).value, confirm: "DELETE" } }); ME = null; toast(t("account_deleted")); go("login"); } catch (err) { say($("#dm"), false, esc(err.message)); } }); });
  }
}

// ------------------------------------------------------------------ home
// Officials and administrators: every function they can use, as boxes at the top of the home page.
const allBoxes = () => `<section class="band"><div class="wrap"><div class="card"><h3>${t("all_functions")}</h3><div class="tiles boxes">${NAV_IN.filter(r => r !== "home" && allowed(r)).concat(["account"]).map(r => `<a class="tile" href="${ROUTES[r].href || "#" + r}"><i>${ic(ROUTES[r].icon)}</i><b>${esc(t(ROUTES[r].nav))}</b></a>`).join("")}</div></div></div></section>`;
async function pgHome(v) {
  const off = ME.role !== "citizen";
  const d = await api("/api/home");
  if (!d.gp) { v.innerHTML = (off ? allBoxes() : "") + needGp(); return; }
  const g = d.gp, n = d.next_meeting;
  v.innerHTML = `${off ? allBoxes() : ""}<section class="hero"><div class="wrap hero-grid"><div><div class="ta-l">${esc(g.district)} · ${esc(g.block)}</div><h1>${t("vanakkam")}, ${esc(ME.name)}</h1>
     <p>${t("home_sub", { gp: esc(g.name) })}</p><div class="cta"><a class="btn s" href="#checkin">${t("n_checkin")}</a><a class="btn o light" href="#grievance">${t("raise_grievance")}</a></div></div>
     <a class="scorecard" href="#panchayat"><small>${t("pai_overall")} · ${esc(paiL())}</small><div class="big" style="color:${scoreCol(g.pai2)}">${num(g.pai2)}</div>${g.grade ? pill(gradeCls(g.grade.grade), gradeLbl(g.grade)) : ""}
       ${g.governance ? `<div class="gov"><span>${t("theme7")}</span><b>${num(g.governance[0])}</b></div>` : ""}<span class="more">${t("see_pai")} →</span></a></div></section>
   <section class="band"><div class="wrap">${(d.notices || []).length ? `<div class="card mb notice-card"><h3>${t("notices")}</h3>${d.notices.map(x => `<div class="li"><span><b>${ut(x.title)}</b>${x.body ? `<br><small>${ut(x.body).replace(/\n/g, "<br>")}</small>` : ""}<br><small class="muted">${x.event_at ? "📅 " + esc(fDT(x.event_at)) + " · " : ""}${esc(fDT(x.created_at))}</small></span>${x.meeting_id ? `<a class="btn o sm" href="#meetings">${t("meeting")}</a>` : ""}</div>`).join("")}</div>` : ""}${kpiRow("", kpiIf(d.my_open_grievances, t("my_open_grievances")), kpiIf(d.camps_upcoming, t("camps_upcoming")), kpiIf(d.works, t("works_tracked")), off ? kpiIf(d.open_grievances, t("open_grievances_gp")) : "")}
     <div class="g2"><div class="card notice-card"><h3>${t("next_meeting")}</h3>${n ? `<div class="date">${esc(fDT(n.starts_at))}</div>${n.status === "live" ? `<span class="live">${t("live")}</span>` : ""}<p><b>${esc(mT(n))}</b><br>${esc(n.venue)}${n.ward ? " · " + t("ward") + " " + esc(n.ward) : ""}</p>${n.agenda_items.length ? `<p class="hint">${n.agenda_items.map(x => esc(tv(x))).join(" · ")}</p>` : ""}<a class="btn o sm" href="#meetings">${t("details")}</a>` : `<div id="nxs"></div>`}</div>
     <div class="card"><h3>${t("quick_links")}</h3><div class="tiles">${["meetings", "schemes", "records", "works", "health"].concat(["women"], document.documentElement.classList.contains("installed") ? [] : ["app"], off ? ["desk"] : []).map(r => `<a class="tile" href="${ROUTES[r].href || "#" + r}"><i>${ic(ROUTES[r].icon)}</i><b>${esc(t(ROUTES[r].nav))}</b></a>`).join("")}</div></div></div><div id="offh"></div></div></section>`;
  fillOff("#offh", d => offGS(d, true));
  if (!n) offData().then(d => { const x = d && d.available && d.gram_sabha.next, el = $("#nxs"); if (!el) return;
    el.innerHTML = x ? `<div class="date">${esc(fDate(new Date(x.date + "T10:00:00+05:30").getTime() / 1000))}</div><p><b>${esc(tv(x.occasion))} – ${t("gs_statutory_one")}</b><br><small class="muted">${t("gs_statutory_hint")}</small></p>` : "";
    if (!x) el.closest(".card").remove(); }).catch(() => {});
}


// ------------------------------------------------------------------ official figures (government publications bundled with the app; each names its source)
const OFF_MEMO = {};  // official figures barely change: reuse them for 2 minutes instead of asking on every page
async function offData() {
  const id = ME && ME.gp ? ME.gp.id : "", k = "g" + id, m = OFF_MEMO[k];
  if (m && Date.now() - m.t < 120000) return m.p;
  const p = api("/api/official" + (id ? "?gp_id=" + id : ""));
  OFF_MEMO[k] = { t: Date.now(), p };
  p.catch(() => { delete OFF_MEMO[k]; });
  return p;
}
const srcTag = (d, k) => { const x = d.sources[k]; return x ? `<p class="src">${t("source")}: ${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(tv(x.title))}</a>` : esc(tv(x.title))} · ${esc(x.as_on)}</p>` : ""; };
const pbars = (rows, col, mx) => `<div class="rows">${rows.map(([n, v]) => `<div class="r"><span>${esc(tv(n))}</span>${bar(mx ? 100 * v / mx : v, col)}<b>${num(v, 1)}%</b></div>`).join("")}</div>`;
// National study on low Gram Sabha participation (NIRDPR for MoPR, 2026): Tamil Nadu next to India, then the national findings.
function offLpgs(d) {
  const n = d.gram_sabha.lpgs_national, s = d.gram_sabha.lpgs_tn; if (!n || !s) return "";
  const mxb = Math.max(...s.barriers.flatMap(x => [x[1], x[2]]));
  return `<details class="card mt offc fold"${matchMedia("(max-width:640px)").matches ? "" : " open"}><summary><h3>${t("lpgs_title")}</h3></summary><p class="hint">${t("lpgs_sub", { n: num(n.coverage.responses, 0), g: n.coverage.gps, s: n.coverage.states })}</p>
    <div class="g2"><div><h4>${t("lpgs_tn_barriers")}</h4><p class="hint"><span class="lg" style="background:var(--sf)"></span> ${esc(tv(d.state))} &nbsp; <span class="lg" style="background:var(--gr)"></span> ${t("india")}</p>
      <div class="rows">${s.barriers.map(([k, a, b]) => `<div class="r"><span>${esc(tv(k))}</span><div>${bar(100 * a / mxb, "var(--sf)")}${bar(100 * b / mxb, "var(--gr)")}</div><b>${num(a, 1)}% · ${num(b, 1)}%</b></div>`).join("")}</div></div>
      <div><h4>${t("lpgs_measures")}</h4>${pbars(s.measures, "var(--ok)")}</div></div>
    <div class="kpis mt">${kpi(num(s.women_pct, 1) + "%", t("lpgs_women_tn"))}${kpi(num(s.scst_pct, 1) + "%", t("lpgs_scst_tn"))}</div><p class="hint">${t("lpgs_cost")}: <b>${esc(tv(s.cost))}</b></p>
    <h4 class="mt">${t("lpgs_national")}</h4><div class="kpis">${n.kpis.map(([k, v]) => kpi(num(v, 1) + "%", tv(k))).join("")}</div>
    <div class="g2 mt"><div><h4>${t("lpgs_notice")}</h4>${pbars(n.notice, "var(--sf)", 50)}<h4 class="mt">${t("lpgs_grv")}</h4>${pbars(n.grievances, "var(--gr)")}</div>
      <div><h4>${t("lpgs_channels")}</h4>${pbars(n.best_channels, "var(--ok)", 50)}<h4 class="mt">${t("lpgs_least")}</h4><p>${n.least_discussed.map(x => esc(tv(x))).join(" · ")}</p><p class="hint">${esc(tv(n.cost_note))}</p></div></div>
    <h4 class="mt">${t("lpgs_infra")}</h4><p class="hint">${t("lpgs_infra_hint")}</p>${pbars(s.infra, "var(--gr)")}${srcTag(d, n.src)}</details>`;
}
// Basic Statistics of Panchayati Raj Institutions 2025 (MoPR): the state's panchayat system in figures, beside India.
function offState(d) {
  const st = d.state_stats; if (!st) return "";
  return `<details class="card mt offc fold"${matchMedia("(max-width:640px)").matches ? "" : " open"}><summary><h3>${t("state_stats_title")}</h3></summary><div class="g2"><div><ul class="facts">${st.tn.map(([k, v]) => `<li><span>${esc(tv(k))}</span><b>${esc(v)}</b></li>`).join("")}</ul></div>
    <div><h4>${t("india")}</h4><ul class="facts">${st.india.map(([k, v]) => `<li><span>${esc(tv(k))}</span><b>${esc(v)}</b></li>`).join("")}</ul><p class="notice-tn mt">${esc(tv(st.election))}</p></div></div>${srcTag(d, st.src)}</details>`;
}
const pct = (a, b) => b ? Math.round(1000 * a / b) / 10 : null;
function offGS(d, compact) {
  const g = d.gram_sabha, rec = g.schedule.filter(x => x.recorded).length, dist = g.sabhasaar_district;
  const ss = [[dist ? d.district : null, dist], [tv(d.state), g.sabhasaar_state], [t("india"), g.sabhasaar_india]].filter(x => x[0] && x[1]);
  const sched = `<div class="sched">${g.schedule.map(x => `<div class="${x.passed ? "p" : ""}"><b>${esc(fDate(new Date(x.date + "T10:00:00+05:30").getTime() / 1000))}</b><br><small>${esc(tv(x.occasion))}</small><br>${x.recorded ? pill("ok", t("recorded_here")) : x.passed ? "" : pill("", t("upcoming"))}</div>`).join("")}</div>`;
  const sabhasaar = `<h4>${t("sabhasaar_title")}</h4>${ss.map(([n, v]) => `<div class="rows"><div class="r"><span>${esc(n)}</span>${bar(pct(v.with_minutes, v.gps), "var(--ok)")}<b>${num(v.with_minutes, 0)} / ${num(v.gps, 0)} (${num(pct(v.with_minutes, v.gps), 1)}%)</b></div></div>`).join("")}${srcTag(d, "sabhasaar")}`;
  if (compact) return `<div class="card mt offc"><h3>${t("gs_statutory", { y: g.year })}</h3><p class="hint">${t("gs_due", { n: g.due_so_far, t: g.per_year })} ${rec ? `· ${t("recorded_here")}: <b>${rec}</b>` : ""}</p>${sched}${dist ? `<p class="hint">${t("sabhasaar_title")} – ${esc(d.district)}: <b>${num(dist.with_minutes, 0)} / ${num(dist.gps, 0)}</b></p>` : ""}${srcTag(d, g.note_src)}</div>`;
  return `<div class="card mt offc"><h3>${t("off_title")} · ${t("n_meetings")}</h3><p class="hint">${t("off_sub")}</p>
    <div class="kpis">${kpi(g.per_year, t("gs_per_year"))}${kpi(g.due_so_far + " / " + g.per_year, t("gs_due_label", { y: g.year }))}${kpiIf(rec, t("recorded_here"))}${dist ? kpi(num(pct(dist.with_minutes, dist.gps), 1) + "%", t("sabhasaar_short", { d: d.district })) : ""}${d.pai_governance ? kpi(num(d.pai_governance.score), t("theme7") + " (PAI)") : ""}</div>
    <h4>${t("gs_statutory", { y: g.year })}</h4>${sched}<p class="hint">${esc(tv(g.note))} ${esc(tv(g.monitoring_app))}</p>${srcTag(d, g.note_src)}
    <div class="g2"><div>${sabhasaar}</div><div><h4>${t("off_events")}</h4>${g.events.map(e => `<div class="li"><span><b>${esc(fDate(new Date(e.date + "T10:00:00+05:30").getTime() / 1000))}</b> – ${esc(tv(e.text))}${srcTag(d, e.src)}</span></div>`).join("")}</div></div>
    <p class="demo">${t("local_records_note")}</p></div>${offLpgs(d)}`;
}
function offWomen(d) {
  const w = d.participation.women_reps, l = d.participation.lpgs;
  return `<div class="card mt offc"><h3>${t("off_title")} · ${t("women_reps")}</h3><div class="kpis">${kpi(w.share_pct + "%", t("women_reps_share"))}${kpi(num(w.vp_presidents, 0), t("vp_presidents"))}${kpi(num(w.ward_members, 0), t("ward_members"))}${kpi(num(w.pu_chairpersons, 0), t("pu_chairs"))}${kpi(num(w.dp_chairpersons, 0), t("dp_chairs"))}${d.participation.india_reps ? kpi(num(pct(d.participation.india_reps.women, d.participation.india_reps.elected), 1) + "%", t("women_reps_india")) : ""}</div>${srcTag(d, w.src)}${w.term_note ? `<p class="notice-tn">${esc(tv(w.term_note))}</p>${srcTag(d, w.term_src)}` : ""}
    ${d.gram_sabha.lpgs_tn ? `<div class="kpis mt">${kpi(num(d.gram_sabha.lpgs_tn.women_pct, 1) + "%", t("lpgs_women_tn"))}${kpi(num(d.gram_sabha.lpgs_tn.scst_pct, 1) + "%", t("lpgs_scst_tn"))}</div>` : ""}
    ${d.participation.lpgs_discomfort ? `<h4 class="mt">${t("lpgs_discomfort")}</h4>${pbars(d.participation.lpgs_discomfort.items, "var(--sf)", 50)}${srcTag(d, d.participation.lpgs_discomfort.src)}` : ""}
    <div class="g2"><div><h4>${t("lpgs_least")}</h4>${l.least_represented.map(([n, v]) => `<div class="rows"><div class="r"><span>${esc(tv(n))}</span>${bar(v * 3, "var(--sf)")}<b>${num(v, 1)}%</b></div></div>`).join("")}</div>
      <div><h4>${t("lpgs_barriers")}</h4>${l.barriers.map(([n, v]) => `<div class="rows"><div class="r"><span>${esc(tv(n))}</span>${bar(v, "var(--sf)")}<b>${num(v, 1)}%</b></div></div>`).join("")}</div></div>${srcTag(d, l.src)}
    ${d.gram_sabha.sabhasaar_district ? `<p class="hint">${t("sabhasaar_title")} – ${esc(d.district)}: <b>${num(d.gram_sabha.sabhasaar_district.with_minutes, 0)} / ${num(d.gram_sabha.sabhasaar_district.gps, 0)}</b></p>${srcTag(d, "sabhasaar")}` : ""}</div>`;
}
function offWorks(d) {
  const w = d.works;
  return `<div class="card mt offc"><h3>${t("off_title")} · ${t("works_state", { s: tv(d.state) })}</h3><p class="hint">${t("off_sub")}</p><ul class="facts">${w.items.map(([k, v]) => `<li><span>${esc(tv(k))}</span><b>${esc(tv(v))}</b></li>`).join("")}</ul>${srcTag(d, w.src)}
    <h4 class="mt">${t("social_audit")}</h4><p>${esc(tv(w.social_audit))}</p>${srcTag(d, w.social_audit_src)}</div>`;
}
function offFin(d) {
  const f = d.finance, mx = Math.max(...f.fc15_vp_crore.map(x => x[1]));
  return `<div class="card mt offc"><h3>${t("off_title")} · ${t("fin_state", { s: tv(d.state) })}</h3><h4>${t("fc15_vp")}</h4>${f.fc15_vp_crore.map(([y, v]) => `<div class="rows"><div class="r"><span>${esc(y)}</span>${bar(100 * v / mx, "var(--gr)")}<b>₹${num(v, 2)} cr</b></div></div>`).join("")}
    <ul class="facts mt">${f.items.map(([k, v]) => `<li><span>${esc(tv(k))}</span><b>${esc(tv(v))}</b></li>`).join("")}</ul>${srcTag(d, f.src)}
    ${f.fc15_state ? (() => { const x = f.fc15_state, m2 = Math.max(...x.years.map(y => y[1])); return `<h4 class="mt">${t("fc15_state")}</h4><div class="kpis">${kpi("₹" + num(x.total, 0) + " cr", t("fc15_total"))}${kpi(num(x.share_pct, 2) + "%", t("fc15_share"))}${kpi("₹" + num(x.release_2024_25, 2) + " / " + num(x.alloc_2024_25, 0) + " cr", t("fc15_release"))}${kpi("₹" + num(x.fc14_total, 2) + " cr", t("fc14_total"))}</div>
      ${x.years.map(([y, v]) => `<div class="rows"><div class="r"><span>${esc(y)}</span>${bar(100 * v / m2, "var(--sf)")}<b>₹${num(v, 0)} cr</b></div></div>`).join("")}${srcTag(d, x.src)}`; })() : ""}</div>`;
}
// Resolutions tab: the statutory Grama Sabha calendar, how many panchayats published minutes (SabhaSaar), and where
// the minutes and resolutions of this village are published. Only sourced, published facts.
function offRes(d) {
  return offGS(d, true) + `<div class="card mt offc"><h3>${t("res_where")}</h3><p class="hint">${t("res_where_hint")}</p><ul class="facts links">
    <li><span><b>${t("res_mo")}</b><br><small class="muted">${t("res_mo_d")}</small></span><a class="btn o sm" href="https://meetingonline.gov.in" target="_blank" rel="noopener">${t("open_portal")} ↗</a></li>
    <li><span><b>${t("ol_meri")}</b><br><small class="muted">${t("ol_meri_d")}</small></span><a class="btn o sm" href="${OFFURL.meri}" target="_blank" rel="noopener">${t("open_portal")} ↗</a></li>
    <li><span><b>${t("res_app")}</b><br><small class="muted">${esc(tv(d.gram_sabha.monitoring_app))}</small></span></li></ul>${srcTag(d, "policy")}</div>`;
}
// Fund documents tab: the published state documents behind the figures on the Budget tab.
function offDocs(d) {
  const rows = [["policy", "doc_policy"], ["bspri", "doc_bspri"], ["sabhasaar", "doc_sabhasaar"], ["lpgs", "doc_lpgs"]].filter(([k]) => d.sources[k] && d.sources[k].url);
  return `<div class="card mt offc"><h3>${t("doc_official")}</h3><p class="hint">${t("doc_official_hint")}</p><ul class="facts links">${rows.map(([k, l]) => `<li><span><b>${t(l)}</b><br><small class="muted">${t(l + "_d")} · ${esc(d.sources[k].as_on)}</small></span><a class="btn o sm" href="${esc(d.sources[k].url)}" target="_blank" rel="noopener">PDF ↗</a></li>`).join("")}</ul></div>`;
}
// Each panchayat's own official records live on government portals that cannot be read automatically; link them,
// with the path to choose there, instead of showing empty tables.
const OFFLINKS = { records: ["egs", "gpdp", "audit", "meri"], works: ["nrega", "egs", "meri"] };
const OFFURL = { egs: "https://egramswaraj.gov.in", gpdp: "https://gpdp.nic.in", audit: "https://auditonline.gov.in", meri: "https://meripanchayat.gov.in", nrega: "https://nrega.nic.in" };
const offLinks = kind => { const g = ME && ME.gp; return `<div class="card mt offc"><h3>${t("ol_title")}</h3>${g ? `<p class="hint">${t("ol_hint", { d: esc(g.district), b: esc(g.block), g: esc(g.name) })}</p>` : ""}
  <ul class="facts links">${OFFLINKS[kind].map(k => `<li><span><b>${t("ol_" + k)}</b><br><small class="muted">${t("ol_" + k + "_d")}</small></span><a class="btn o sm" href="${OFFURL[k]}" target="_blank" rel="noopener">${t("open_portal")} ↗</a></li>`).join("")}</ul></div>`; };
const fillOff = (sel, fn, alive) => offData().then(d => { const el = $(sel); if (el && d.available && (!alive || alive())) el.innerHTML = fn(d); }).catch(() => {});

// ------------------------------------------------------------------ panchayat & PAI
async function pgPanchayat(v, alive) {
  v.innerHTML = page(t("n_panchayat"), t("pai_sub"), `<div class="card"><div id="pk"></div></div><div id="gpd"></div>`);
  const init = VIEWGP || (ME && ME.gp) || store.get("sp_last_gp", null);
  const show = async id => { VIEWGP = null; let d; try { d = await api("/api/pai/gp/" + id); } catch (e) { if (alive()) $("#gpd").innerHTML = `<div class="card mt"><div class="msg show b">${esc(e.message)}</div></div>`; return; }
    if (!alive()) return; VIEWGP = d.gp; store.set("sp_last_gp", d.gp); drawGp($("#gpd"), d); };
  picker($("#pk"), show, init && init.district_id ? init : null);
  if (init && init.id) show(init.id); else $("#gpd").innerHTML = `<div class="card mt">${empty(t("pick_village"))}</div>`;
}
function drawGp(box, d) {
  const g = d.gp, p2 = d.pai2, p1 = d.pai1, info = d.info, r = d.rank;
  const delta = p2.overall != null && p1.overall != null ? p2.overall - p1.overall : null;
  const canEdit = ME && (ME.role === "admin" || (ME.role === "official" && ME.gp && ME.gp.id === g.id));
  const mine = ME && ME.gp && ME.gp.id === g.id;
  const hasP1 = (p1.themes || []).some(x => x && x.score != null);
  const th = (p2.themes || []).map((x, i) => { const p1x = p1.themes ? p1.themes[i] : null;
    return `<tr class="${i === 7 ? "hl" : ""}"><td>${t("theme" + i)}</td><td style="min-width:120px">${bar(x.score, scoreCol(x.score))}</td><td class="n"><b>${num(x.score)}</b></td><td>${x.grade ? pill(gradeCls(x.grade), x.grade) : ""}</td>${hasP1 ? `<td class="n">${p1x && p1x.score != null ? num(p1x.score) : ""}</td>` : ""}<td class="n">${num(d.block_theme_avg && d.block_theme_avg[i])}</td><td class="n">${num(d.district_theme_avg && d.district_theme_avg[i])}</td></tr>`; }).join("");
  const row = (lab, k, f) => info && info[k] ? `<dt>${t(lab)}</dt><dd>${f ? f(info[k]) : esc(info[k])}</dd>` : "";
  const infoRows = (info && info.head_name ? `<dt>${t("head")}</dt><dd>${esc(info.head_title || "")} ${esc(info.head_name)}${info.head_phone ? " · " + tel(info.head_phone) : ""}</dd>` : "")
    + (info && info.secretary_name ? `<dt>${t("secretary")}</dt><dd>${esc(info.secretary_name)}${info.secretary_phone ? " · " + tel(info.secretary_phone) : ""}</dd>` : "")
    + row("office", "office_address") + row("office_hours", "office_hours") + row("email", "email") + row("population", "population", x => num(x, 0))
    + row("households", "households", x => num(x, 0)) + row("wards", "wards") + row("lgd_code", "lgd_code")
    + (d.quorum ? `<dt>${t("quorum")}</dt><dd>${d.quorum} (${t("women_min")} ${Math.ceil(d.quorum / 3)})</dd>` : "");

  box.innerHTML = `<div class="gphead"><div><h2>${esc(g.name)}</h2><p class="sub">${t("village_panchayat")} · ${esc(g.block)} ${t("block").toLowerCase()} · ${esc(g.district)} · ${esc(tv(g.state))}</p></div>
     ${ME && !mine && ME.role !== "official" ? `<button class="btn o sm" id="setMine" type="button">${t("set_my_village")}</button>` : ""}</div>
   <div class="g3 pai-top"><div class="card center"><small>${t("pai_overall")} · ${esc(paiL())}</small><div class="ring" style="--v:${p2.overall || 0};--c:${scoreCol(p2.overall)}"><div><b>${num(p2.overall)}</b><small>/100</small></div></div>${p2.grade ? pill(gradeCls(p2.grade.grade), gradeLbl(p2.grade)) : pill("w", t("no_score"))}
      ${p1.overall != null ? `<p class="hint">${esc(paiP())}: <b>${num(p1.overall)}</b>${delta != null ? ` <span style="color:${delta >= 0 ? "var(--ok)" : "var(--bad)"}">${delta >= 0 ? "▲" : "▼"} ${num(Math.abs(delta))}</span>` : ""}</p>` : ""}</div>
    <div class="card"><h3>${t("ranking")}</h3>${["block", "district", "state"].map(k => r[k] ? `<div class="rankrow"><span>${t("rank_in_" + k)}</span><b>${num(r[k].rank, 0)} / ${num(r[k].of, 0)}</b><small>${t("average")}: ${num(r[k].avg)}</small></div>` : "").join("") || empty(t("no_score"))}</div>
    <div class="card gov-card"><h3>${t("theme7")}</h3>${p2.themes ? `<div class="big" style="color:${scoreCol(p2.themes[7].score)}">${num(p2.themes[7].score)}</div>${pill(gradeCls(p2.themes[7].grade), p2.themes[7].grade || "")}<p class="hint">${t("block")}: ${num(d.block_theme_avg && d.block_theme_avg[7])} · ${t("district")}: ${num(d.district_theme_avg && d.district_theme_avg[7])}</p>` : empty(t("no_score"))}</div></div>
   <div class="card mt" style="padding:0;overflow:hidden"><div class="pad"><h3>${t("theme_scores")}</h3></div><div class="scroll"><table class="stack cmp"><thead><tr><th>${t("theme")}</th><th></th><th class="n">${esc(PAIV.latest.year)}</th><th>${t("grade")}</th>${hasP1 ? `<th class="n">${esc((PAIV.previous || {}).year || "")}</th>` : ""}<th class="n">${t("block_avg")}</th><th class="n">${t("district_avg")}</th></tr></thead><tbody>${th || `<tr><td colspan="7">${empty(t("no_score"))}</td></tr>`}</tbody></table></div></div>
   <div class="g2 mt"><div class="card profile"><h3>${t("village_info")}</h3>
      <p class="notice-tn">${t("tn_special_officers")}</p>
      ${infoRows ? `<dl>${infoRows}</dl>` : canEdit ? `<p class="hint">${t("info_add_hint")}</p>` : ""}
      ${d.officials.length ? `<p class="hint">${t("officials_here")}: ${d.officials.map(o => esc(o.name) + (o.designation ? " (" + esc(tv(o.designation)) + ")" : "")).join(", ")}</p>` : ""}
      ${info && info.updated_at ? `<p class="hint">${t("updated_on")} ${esc(fDate(info.updated_at))}</p>` : ""}
      <h4 class="mt">${t("off_contacts")}</h4><ul class="facts links">${[["district", "https://tnrd.tn.gov.in/rd_pt_districts_contacts.htm"], ["block", "https://tnrd.tn.gov.in/block_contacts.php"], ["village", "https://tnrd.tn.gov.in/village_contacts.php"]].map(([k, u]) => `<li><span>${t("oc_" + k, { d: esc(g.district), b: esc(g.block) })}</span><a class="btn o sm" href="${u}" target="_blank" rel="noopener">${t("open_portal")} ↗</a></li>`).join("")}
        <li><span>${t("cm_helpline")}</span><a class="btn s sm" href="tel:1100">1100</a></li></ul><p class="src">${t("source")}: <a href="https://tnrd.tn.gov.in/sitemap1.html" target="_blank" rel="noopener">${t("oc_src")}</a></p>
      ${canEdit ? `<button class="btn o sm" id="editInfo" type="button">${t("edit_details")}</button>` : ""}</div>
    <div class="card"><h3>${t("villages_in_block", { b: esc(g.block) })}</h3><div id="blk" class="scroll" style="max-height:420px;overflow-y:auto"></div></div></div>
   <div class="card mt"><h3>${t("district_summary", { d: esc(g.district) })}</h3><div id="dsum"></div></div><div id="offp"></div>
   <div class="card mt"><h3>${t("download_reports")}</h3><p class="hint">${t("download_reports_sub")}</p><div class="cta">
     <a class="btn p sm" href="/api/reports/pai.csv?scope=gp&id=${g.id}" download>${ic("doc")}${t("report_gp_full", { g: esc(g.name) })}</a><button class="btn o sm noprint" type="button" data-print="1">${ic("doc")}${t("print")} · PDF</button>
     <a class="btn o sm" href="/api/reports/pai.csv?scope=block&id=${g.block_id}" download>${ic("doc")}${t("report_block", { b: esc(g.block) })}</a>
     <a class="btn o sm" href="/api/reports/pai.csv?scope=district&id=${g.district_id}" download>${ic("doc")}${t("report_district", { d: esc(g.district) })}</a>
     <a class="btn o sm" href="/api/reports/pai.csv?scope=state" download>${ic("doc")}${t("report_state", { s: esc(tv(g.state)) })}</a></div></div>
   ${pai3Note()}<p class="demo">${t("pai_source", { l: paiL(), p: paiP() })} ${d.meta ? t("fetched_on") + " " + esc(d.meta.fetched_at) + "." : ""}</p>`;
  gpsOf(g.block_id).then(list => { const sorted = [...list].sort((a, b) => (b.pai2 ?? -1) - (a.pai2 ?? -1));
    $("#blk").innerHTML = `<table><thead><tr><th>#</th><th>${t("village")}</th><th class="n">PAI</th><th class="n">${t("theme7_short")}</th></tr></thead><tbody>${sorted.map((x, i) => `<tr class="${x.id === g.id ? "hl" : ""} click" data-id="${x.id}"><td>${i + 1}</td><td>${esc(x.name)}</td><td class="n">${num(x.pai2)}</td><td class="n">${num(x.governance)}</td></tr>`).join("")}</tbody></table>`;
    $("#blk").addEventListener("click", async e => { const tr = e.target.closest("tr[data-id]"); if (!tr) return; const dd = await api("/api/pai/gp/" + tr.dataset.id); VIEWGP = dd.gp; store.set("sp_last_gp", dd.gp); render(); }); });
  api("/api/pai/top?district_id=" + g.district_id).then(tp => { const gr = ["A+", "A", "B", "C", "D"];
    $("#dsum").innerHTML = `<div class="kpis">${kpi(num(tp.count, 0), t("villages_scored"))}${gr.map(x => tp.grades[x] ? kpi(num(tp.grades[x], 0), x + " · " + t("grade_" + x)) : "").join("")}</div><div class="g2"><div><h4>${t("top_villages")}</h4><ol>${tp.top.map(x => `<li>${esc(x.name)} <small class="muted">${esc(x.block)}</small> – <b>${num(x.score)}</b></li>`).join("")}</ol></div><div><h4>${t("needs_support")}</h4><ol>${tp.bottom.map(x => `<li>${esc(x.name)} <small class="muted">${esc(x.block)}</small> – <b>${num(x.score)}</b></li>`).join("")}</ol></div></div>`; }).catch(() => { const el = $("#dsum"); if (el) el.innerHTML = ""; });
  const sm = $("#setMine"); if (sm) sm.addEventListener("click", async () => { try { ME = (await api("/api/auth/me", { method: "PATCH", body: { gp_id: g.id } })).user; toast(t("saved")); buildNav(); sm.remove(); } catch (e) { toast(e.message, true); } });
  const ed = $("#editInfo"); if (ed) ed.addEventListener("click", () => editInfo(g, info || {}));
  fillOff("#offp", offState);
}
function editInfo(g, i) {
  const F = [["head_title", "head_title"], ["head_name", "head_name"], ["head_phone", "head_phone"], ["secretary_name", "secretary"], ["secretary_phone", "secretary_phone"], ["office_address", "office"], ["office_hours", "office_hours"], ["email", "email"], ["lgd_code", "lgd_code"], ["population", "population", 1], ["households", "households", 1], ["wards", "wards", 1]];
  const b = openDlg(t("edit_details") + " – " + g.name, `<form id="ef">${F.map(([k, l, n]) => `<label for="e_${k}">${t(l)}</label><input id="e_${k}" value="${esc(i[k] ?? "")}" ${n ? 'inputmode="numeric"' : ""}>`).join("")}<p class="hint">${t("population_hint")}</p><button class="btn p wide mt">${t("save")}</button><div class="msg" id="em"></div></form>`);
  $("#ef", b).addEventListener("submit", e => { e.preventDefault(); const body = {}; F.forEach(([k, , n]) => { const x = $("#e_" + k).value.trim(); body[k] = n ? (x ? parseInt(x, 10) : null) : x; });
    busy(e.target, async () => { try { await api(`/api/gp/${g.id}/info`, { method: "PUT", body }); dlg.close(); toast(t("saved")); render(); } catch (err) { say($("#em"), false, esc(err.message)); } }); });
}

// ------------------------------------------------------------------ meetings
let SELMEET = store.get("sp_selmeet", null);
async function pgMeetings(v, alive) {
  if (!ME.gp) { v.innerHTML = needGp(); return; }
  if (SELMEET) return meetingDetail(v, SELMEET, alive);
  const d = await api("/api/meetings"); if (!alive()) return;
  const ms = d.meetings, up = ms.filter(m => m.status === "upcoming").sort((a, b) => a.starts_at - b.starts_at)[0];
  const done = ms.filter(m => m.status !== "upcoming" && m.kind !== "mahila"), tot = done.reduce((a, m) => a + m.checkins, 0), wom = done.reduce((a, m) => a + m.women, 0);
  v.innerHTML = page(t("n_meetings"), t("meetings_sub"), `${done.length ? `<div class="kpis">${kpi(done.length, t("meetings_held"))}${kpiIf(tot ? Math.round(tot / done.length) : null, t("avg_attendance"))}${kpiIf(tot ? Math.round(100 * wom / tot) + "%" : null, t("women_share"))}${done.some(m => m.quorum) ? kpi(done.filter(m => m.quorum_met).length + " / " + done.filter(m => m.quorum).length, t("quorum_met")) : ""}</div>
    <p class="hint">${t("local_kpi_note")}</p>` : ""}
    <div class="card mt" style="padding:0;overflow:hidden"${ms.length ? "" : " hidden"}><div class="scroll"><table class="stack"><thead><tr><th>${t("date")}</th><th>${t("meeting")}</th><th class="n">${t("checkins")}</th><th class="n">${t("photo_count")}</th><th class="n">${t("women")}</th><th>${t("quorum")}</th><th>${t("integrity")}</th></tr></thead>
    <tbody>${ms.map(m => `<tr class="click" data-id="${m.id}" tabindex="0"><td>${esc(fDate(m.starts_at))} ${m.status === "live" ? `<span class="live">${t("live")}</span>` : m.status === "upcoming" ? pill("w", t("upcoming")) : ""}</td><td>${esc(mT(m))}</td><td class="n">${m.checkins}</td><td class="n">${m.photo_estimate ?? ""}</td><td class="n">${m.women}</td><td>${m.status === "upcoming" || !m.quorum ? "" : m.quorum_met ? pill("ok", t("met")) : pill("b", t("not_met"))}</td><td>${m.integrity == null ? "" : riskPill(m.integrity)}</td></tr>`).join("")}</tbody></table></div></div>
    ${pastMeetings(ms.filter(m => m.status !== "upcoming"))}
    <div class="card mt" id="sug"></div><div id="offgs"></div>`);
  const pm = $("#pastm", v); if (pm) { loadPhotos(pm); bindPhotos(pm, () => render()); pm.addEventListener("click", e => { const b = e.target.closest(".pmo"); if (b) { SELMEET = +b.dataset.id; render(); } }); }
  $("tbody", v).addEventListener("click", e => { const tr = e.target.closest("tr[data-id]"); if (tr) { SELMEET = +tr.dataset.id; render(); } });
  $("tbody", v).addEventListener("keydown", e => { const tr = e.target.closest("tr[data-id]"); if (tr && e.key === "Enter") { SELMEET = +tr.dataset.id; render(); } });
  suggestionsBox($("#sug"), up);
  fillOff("#offgs", d => offGS(d), alive);
}
// Past meetings on the Gram Sabha page: photos (with count, time and place) and the minutes, without opening each one.
const pastMeetings = past => `<div class="card mt"><h3>${t("past_meetings")}</h3><p class="hint">${t("past_meetings_sub")}</p>${past.length ? `<div class="pastm" id="pastm">${past.map(m => `<article class="pm">
  <div class="pm-h"><div><b>${esc(mT(m))}</b> ${m.status === "live" ? `<span class="live">${t("live")}</span>` : ""}<br><small class="muted">${esc(fDT(m.starts_at))}${m.venue ? " · " + esc(m.venue) : ""}${m.ward ? " · " + t("ward") + " " + esc(m.ward) : ""}</small></div><button class="btn o sm pmo" data-id="${m.id}" type="button">${t("details")}</button></div>
  <div class="mini pm-k"><span>${t("checkins")}: <b>${m.checkins}</b></span>${m.photo_estimate != null ? `<span>${t("photo_count")}: <b>${m.photo_estimate}</b></span>` : ""}${m.attended_count != null ? `<span>${t("attended_count")}: <b>${m.attended_count}</b></span>` : ""}<span>${t("women")}: <b>${m.women}</b></span></div>
  ${(m.photos || []).length ? `<div class="thumbs">${m.photos.map(p => `<figure><img data-pid="${p.id}" data-thumb="1" alt="${esc(t("proof_photos"))}"><figcaption>${photoCap(p)}</figcaption></figure>`).join("")}</div>` : `<p class="hint">${t("no_photos_yet")}</p>`}
  <h4 class="mt">${t("mom")}</h4>${m.has_mom ? `${m.mom_excerpt ? `<div class="momtext">${esc(m.mom_excerpt)}</div>` : ""}<div class="mini mt">${m.mom_name ? `<a class="btn o sm" href="/api/meetings/${m.id}/mom/file">${t("download")} ${esc(m.mom_name)}</a>` : ""}${m.mom_long ? `<button class="btn o sm pmo" data-id="${m.id}" type="button">${t("read_full")}</button>` : ""}</div>` : `<p class="hint">${t("mom_none")}</p>`}
  </article>`).join("")}</div>` : empty(t("no_past_meetings"))}</div>`;
const riskPill = s => s >= 75 ? pill("ok", t("risk_low") + " · " + s) : s >= 55 ? pill("w", t("risk_medium") + " · " + s) : pill("b", t("risk_high") + " · " + s);
async function suggestionsBox(box, m) {
  if (!box) return;
  const nb = box.cloneNode(false); box.replaceWith(nb); box = nb;
  if (!m) { box.remove(); return; }
  const l = (await api(`/api/meetings/${m.id}/suggestions`)).suggestions;
  box.innerHTML = `<h3>${t("suggest_title")}</h3><p class="hint">${t("suggest_for", { m: esc(mT(m)), d: esc(fDT(m.starts_at)) })}</p>
   <form id="sgf" class="mini"><input id="sgt" maxlength="300" placeholder="${esc(t("suggest_ph"))}" style="flex:1 1 260px" aria-label="${esc(t("suggest_title"))}"><button class="btn p sm">${t("suggest")}</button></form><div class="msg" id="sgm"></div>
   ${l.map(x => `<div class="sug"><button class="vote${x.mine ? " on" : ""}" data-id="${x.id}" type="button" aria-pressed="${!!x.mine}">▲<b>${x.votes}</b></button><div><div>${ut(x.text)}</div><small class="muted">${esc(x.author)} · ${esc(fDate(x.created_at))}</small> ${x.status !== "Open" ? pill(x.status === "Accepted" ? "ok" : "b", t("sug_" + x.status)) : ""}${ME.role !== "citizen" && x.status === "Open" ? ` <button class="rowbtn sgA" data-id="${x.id}" type="button">${t("add_to_agenda")}</button> <button class="rowbtn sgD" data-id="${x.id}" type="button">${t("decline")}</button>` : ""}</div></div>`).join("") || empty(t("no_suggestions"))}`;
  $("#sgf", box).addEventListener("submit", e => { e.preventDefault(); const tx = $("#sgt").value.trim(); if (tx.length < 5) return say($("#sgm"), false, t("v_min5"));
    busy(e.target, async () => { try { await api(`/api/meetings/${m.id}/suggestions`, { method: "POST", body: { text: tx } }); suggestionsBox(box, m); } catch (err) { say($("#sgm"), false, esc(err.message)); } }); });
  box.addEventListener("click", async e => { const vb = e.target.closest(".vote"), a = e.target.closest(".sgA"), dd = e.target.closest(".sgD");
    try { if (vb) await api(`/api/suggestions/${vb.dataset.id}/vote`, { method: "POST" }); else if (a || dd) await api(`/api/suggestions/${(a || dd).dataset.id}`, { method: "PATCH", body: { status: a ? "Accepted" : "Declined" } }); else return; suggestionsBox(box, m); } catch (err) { toast(err.message, true); } });
}
async function meetingDetail(v, id, alive) {
  let m; try { m = await api("/api/meetings/" + id); } catch (e) { SELMEET = null; store.set("sp_selmeet", null); throw e; } if (!alive()) return;
  const i = m.integrity, max = Math.max(m.checkins, m.photo_estimate || 0, 1);
  const resT = rs => rs.length ? `<table><thead><tr><th>${t("no")}</th><th>${t("subject")}</th><th>${t("decision")}</th><th>${t("status")}</th></tr></thead><tbody>${rs.map(r => `<tr><td>${esc(r.number)}</td><td>${ut(r.subject)}</td><td>${esc(tv(r.decision))}</td><td>${esc(tv(r.impl_status))}</td></tr>`).join("")}</tbody></table>` : empty(t("none_recorded"));
  v.innerHTML = page(mT(m), `${fDT(m.starts_at)} – ${fTime(m.ends_at)} · ${m.venue}`, `
    <p><button class="btn o sm" id="back" type="button">← ${t("back")}</button> ${ME.role !== "citizen" && m.status !== "completed" ? `<a class="btn p sm" href="#desk" id="runIt">${t("run_meeting")}</a>` : ""}</p>
    <div class="g2"><div class="card"><h3>${t("details")}</h3><dl class="dl">${m.ward ? `<dt>${t("ward")}</dt><dd>${esc(m.ward)}</dd>` : ""}${m.chairperson ? `<dt>${t("chairperson")}</dt><dd>${esc(m.chairperson)}</dd>` : ""}${m.departments ? `<dt>${t("departments")}</dt><dd>${esc(m.departments)}</dd>` : ""}<dt>${t("quorum")}</dt><dd>${m.quorum || ""}</dd><dt>${t("notice")}</dt><dd>${num(Math.max(0, m.notice_days), 1)} ${t("days")}</dd>${m.created_by ? `<dt>${t("created_by")}</dt><dd>${esc(m.created_by)}</dd>` : ""}${m.attended_count != null ? `<dt>${t("attended_count")}</dt><dd><b>${m.attended_count}</b></dd>` : ""}${m.officials_count != null ? `<dt>${t("officials_count")}</dt><dd><b>${m.officials_count}</b></dd>` : ""}${m.officials_present ? `<dt>${t("officials_present")}</dt><dd>${esc(m.officials_present)}</dd>` : ""}</dl>
       <h4>${t("agenda")}</h4>${m.agenda_items.length ? `<ol>${m.agenda_items.map(x => `<li>${esc(tv(x))}</li>`).join("")}</ol>` : empty(t("none_recorded"))}${m.agenda_notes ? `<p>${ut(m.agenda_notes)}</p>` : ""}</div>
     <div class="card"><h3>${t("verification")}</h3>${m.status === "upcoming" ? empty(t("report_after_start")) : `<div class="gauge"><div class="ring" style="--v:${i.score || 0};--c:${scoreCol(i.score)}"><div><b>${i.score ?? ""}</b><small>/100</small></div></div><div class="rows" style="flex:1"><div class="r"><span>${t("checkins")}</span>${bar(100 * m.checkins / max)}<b>${m.checkins}</b></div><div class="r"><span>${t("photo_count")}</span>${bar(100 * (m.photo_estimate || 0) / max, "var(--sf)")}<b>${m.photo_estimate ?? ""}</b></div><div class="r"><span>${t("women")}</span>${bar(100 * m.women / max, "#c0567a")}<b>${m.women}</b></div></div></div>
       <ul class="reasons">${i.reasons.map(r => `<li class="${r.level}">${ut(r.text)}</li>`).join("")}</ul><p class="demo">${ut(i.note || "")}</p>`}</div></div>
    <div class="g2 mt"><div class="card"><h3>${t("atr")}${m.previous ? ` (${esc(fDate(m.previous.starts_at))})` : ""}</h3>${resT(m.action_taken)}<h3 class="mt">${t("resolutions_passed")}</h3>${resT(m.resolutions)}</div>
     <div class="card"><h3>${t("mom")}</h3>${m.has_mom ? `${m.mom_name ? `<p><a class="btn p sm" href="/api/meetings/${m.id}/mom/file">${t("download")} ${esc(m.mom_name)}</a></p>` : ""}${m.mom_text ? `<div class="momtext">${esc(m.mom_text)}</div>` : ""}` : empty(t("mom_none"))}</div></div>
    ${m.photos.length ? `<div class="card mt" id="mdph"><h3>${t("proof_photos")}</h3><div class="thumbs">${m.photos.map(p => `<figure><img data-pid="${p.id}" data-thumb="1" alt="${esc(t("proof_photos"))}"><figcaption>${photoCap(p)}${photoActs(p)}</figcaption></figure>`).join("")}</div></div>` : ""}`);
  loadPhotos(v); const mdph = $("#mdph", v); if (mdph) bindPhotos(mdph, () => render());
  store.set("sp_selmeet", id);
  $("#back").addEventListener("click", () => { SELMEET = null; store.set("sp_selmeet", null); render(); });
  const ri = $("#runIt"); if (ri) ri.addEventListener("click", () => { DESKMEET = m.id; });
}

// ------------------------------------------------------------------ attendance check-in (room code → name → voter ID last 4 + ward → phone)
async function pgCheckin(v) {
  const S = { step: 1, token: null, meeting: null };
  v.innerHTML = page(t("n_checkin"), t("checkin_sub"), `<div class="g2"><div class="card"><ol class="stepper" id="stp">${[1, 2, 3, 4].map(n => `<li data-s="${n}">${t("step" + n)}</li>`).join("")}</ol><div id="sbody"></div></div>
    <div class="card">${ME ? `<h3>${t("my_attendance")}</h3><div id="mya">${t("loading")}</div>` : `<h3>${t("how_it_works")}</h3><ol class="plain"><li>${t("how1")}</li><li>${t("how2")}</li><li>${t("how3")}</li><li>${t("how4")}</li></ol>`}<p class="hint">${t("privacy_checkin")}</p></div></div>`);
  const body = $("#sbody"), D = { name: ME ? ME.name : "", gender: ME ? ME.gender : "", last4: "", ward: ME && ME.ward ? String(ME.ward) : "", mobile: ME ? ME.mobile : "", owner: "own" };
  const mark = () => $$("#stp li").forEach(li => { li.classList.toggle("on", +li.dataset.s === S.step); li.classList.toggle("done", +li.dataset.s < S.step); });
  const steps = {
    1: () => `<form id="sf"><label for="c1">${t("room_code")}</label><input id="c1" class="code-in" inputmode="numeric" maxlength="7" autocomplete="off" placeholder="••• •••"><p class="hint">${t("room_code_hint")}</p><button class="btn p wide">${t("next")}</button><div class="msg" id="sm"></div></form>`,
    2: () => `<div class="mbox">${esc(mT({ kind: S.meeting.kind, occasion: S.meeting.occasion, title: S.meeting.meeting }))}<br><small>${esc(S.meeting.panchayat)} · ${esc(S.meeting.venue)}</small></div><form id="sf"><label for="c2">${t("name_aadhaar")}</label><input id="c2" maxlength="80" value="${esc(D.name)}" autocomplete="name"><p class="hint">${t("name_aadhaar_hint")}</p><label>${t("gender")}</label>${genderRadios("cg")}<button class="btn p wide mt">${t("next")}</button><div class="msg" id="sm"></div></form>`,
    3: () => { const mw = S.meeting.meeting_ward, W = S.meeting.wards || []; if (mw) D.ward = mw;
      return `<form id="sf"><label for="c3">${t("voter_last4")}</label><input id="c3" class="code-in" inputmode="numeric" maxlength="4" autocomplete="off" placeholder="••••" value="${esc(D.last4)}"><p class="hint">${t("voter_hint")}</p>
        <label for="c3w">${t("your_ward")}</label>${W.length ? `<select id="c3w"${mw ? " disabled" : ""}><option value="">${t("choose")}</option>${W.map(w => `<option value="${esc(w)}"${w === D.ward ? " selected" : ""}>${t("ward")} ${esc(w)}</option>`).join("")}</select>` : `<input id="c3w" maxlength="20" inputmode="numeric" value="${esc(D.ward)}"${mw ? " disabled" : ""}>`}
        ${mw ? `<p class="hint"><b>${t("ward_only", { w: esc(mw) })}</b></p>` : ""}${S.meeting.voter_list ? `<p class="hint">${t("voter_list_on")}</p>` : ""}<button class="btn p wide mt">${t("next")}</button><div class="msg" id="sm"></div></form>`; },
    4: () => `<form id="sf"><label for="c4">${t("phone_number")}</label><input id="c4" type="tel" inputmode="numeric" maxlength="10" value="${esc(D.mobile)}"><label>${t("whose_phone")}</label><div class="seg">${["own", "family", "borrowed"].map(o => `<label><input type="radio" name="co" value="${o}" ${D.owner === o ? "checked" : ""}> ${t("phone_" + o)}</label>`).join("")}</div>
         <div class="confirm"><b>${t("confirm")}</b><br>${esc(D.name)} · ${t("g_" + D.gender)} · ${t("ward")} ${esc(D.ward)} · ${t("voter_id")} XXXXXX${esc(D.last4)}</div><button class="btn s wide">${t("submit_checkin")}</button><div class="msg" id="sm"></div></form>`,
  };
  const draw = () => { mark(); body.innerHTML = steps[S.step](); const f = $("#sf"); if (S.step === 2 && D.gender) { const r = f.querySelector(`input[value=${D.gender}]`); if (r) r.checked = true; }
    (f.querySelector("input") || {}).focus && f.querySelector("input").focus();
    f.addEventListener("submit", e => { e.preventDefault(); const m = $("#sm");
      if (S.step === 1) { const c = $("#c1").value.replace(/\D/g, ""); if (c.length !== 6) return say(m, false, t("v_code")); busy(f, async () => { try { const r = await api("/api/checkin/start", { method: "POST", body: { code: c } }); S.token = r.token; S.meeting = r; S.step = 2; draw(); } catch (err) { say(m, false, esc(err.message)); } }); }
      else if (S.step === 2) { D.name = $("#c2").value.trim(); D.gender = (f.querySelector("input[name=cg]:checked") || {}).value; if (D.name.length < 2) return say(m, false, t("v_name")); if (!D.gender) return say(m, false, t("v_gender")); S.step = 3; draw(); }
      else if (S.step === 3) { D.last4 = $("#c3").value.trim(); D.ward = S.meeting.meeting_ward || $("#c3w").value.trim(); if (!/^\d{4}$/.test(D.last4)) return say(m, false, t("v_last4")); if (!D.ward) return say(m, false, t("v_ward")); S.step = 4; draw(); }
      else { D.mobile = $("#c4").value.trim(); D.owner = (f.querySelector("input[name=co]:checked") || {}).value || "own"; if (!MOB.test(D.mobile)) return say(m, false, t("v_mobile"));
        busy(f, async () => { try { const r = await api("/api/checkin", { method: "POST", body: { token: S.token, name: D.name, voter_last4: D.last4, ward: D.ward, gender: D.gender, mobile: D.mobile, phone_owner: D.owner } });
          $$("#stp li").forEach(li => li.classList.add("done"));
          body.innerHTML = `<div class="receipt"><div class="tick">✓</div><h3>${t("checked_in")}</h3><p><b>${esc(r.name)}</b> · ${t("ward")} ${esc(r.ward)} · ${t("voter_id")} ${esc(r.masked_voter_id)}<br>${esc(mT({ kind: r.kind, occasion: r.occasion, title: r.meeting }))}<br>${esc(fDT(r.at))}</p><p class="big2">${esc(r.receipt)}</p><button class="btn o" id="another" type="button">${t("checkin_another")}</button></div>`;
          $("#another").addEventListener("click", () => { S.step = 2; D.name = ""; D.last4 = ""; D.gender = ""; draw(); }); loadMine(); } catch (err) { say(m, false, esc(err.message)); if (err.message && /expired|room code/i.test(err.message)) { S.step = 1; setTimeout(draw, 1500); } } }); }
    }); };
  const loadMine = async () => { if (!ME) return; try { const c = (await api("/api/checkin/mine")).checkins; $("#mya").innerHTML = c.length ? c.map(x => `<div class="li"><span><b>${esc(mT(x))}</b><br><small>${esc(x.name)} · ${esc(fDT(x.created_at))}</small></span>${pill(x.verify_status === "verified" ? "ok" : x.verify_status === "pending" ? "w" : "b", t("vs_" + x.verify_status))}</div>`).join("") : `<ol class="plain"><li>${t("how1")}</li><li>${t("how2")}</li><li>${t("how3")}</li><li>${t("how4")}</li></ol>`; if (!c.length) { const h = $("#mya").previousElementSibling; if (h) h.textContent = t("how_it_works"); } } catch (e) {} };
  draw(); loadMine();
}

// ------------------------------------------------------------------ records: resolutions, budget, documents
let RECTAB = "res";
async function pgRecords(v, alive) {
  if (!ME.gp) { v.innerHTML = needGp(); return; }
  // All three tabs, always. Each shows what this Panchayat has entered, and below it the official, published
  // information for the state (sourced) and where the village's own records are published.
  const RD = null, BD = null, tabs = ["res", "bud", "docs"];
  if (!tabs.includes(RECTAB)) RECTAB = "res";
  v.innerHTML = page(t("n_records"), t("records_sub"), `<div class="tabs inline">${tabs.map(x => `<button data-t="${x}" aria-selected="${RECTAB === x}">${t("tab_" + x)}</button>`).join("")}</div><div id="rb"></div><div id="offr"></div>${offLinks("records")}`);
  fillOff("#offr", RECTAB === "bud" ? offFin : RECTAB === "res" ? offRes : offDocs, alive);
  $$(".tabs.inline button", v).forEach(b => b.addEventListener("click", () => { RECTAB = b.dataset.t; render(); }));
  const box = $("#rb"), off = ME.role !== "citizen";
  if (RECTAB === "res") {
    const d = RD || await api("/api/resolutions"); if (!alive()) return;
    let ms = []; if (off) ms = (await api("/api/meetings")).meetings.filter(m => m.status !== "upcoming");
    box.innerHTML = `${off ? `<details class="card mb"><summary><b>${t("add_resolution")}</b></summary><form id="raf" class="mt"><label for="ra_m">${t("meeting")}</label><select id="ra_m">${ms.map(m => `<option value="${m.id}">${esc(fDate(m.starts_at))} · ${esc(mT(m))}</option>`).join("")}</select>
        <label for="ra_s">${t("subject")}</label><input id="ra_s" maxlength="200"><label for="ra_t">${t("full_text")}</label><textarea id="ra_t" maxlength="5000"></textarea>
        <div class="g2"><div><label for="ra_mv">${t("moved_by")}</label><input id="ra_mv" maxlength="80"></div><div><label for="ra_sc">${t("seconded_by")}</label><input id="ra_sc" maxlength="80"></div></div>
        <div class="g3"><div><label for="ra_vf">${t("votes_for")}</label><input id="ra_vf" inputmode="numeric"></div><div><label for="ra_va">${t("votes_against")}</label><input id="ra_va" inputmode="numeric"></div><div><label for="ra_vb">${t("votes_abstain")}</label><input id="ra_vb" inputmode="numeric"></div></div>
        <div class="g2"><div><label for="ra_d">${t("decision")}</label><select id="ra_d">${d.decisions.map(x => `<option value="${esc(x)}">${esc(tv(x))}</option>`).join("")}</select></div><div><label for="ra_i">${t("impl_status")}</label><select id="ra_i">${d.impl_statuses.map(x => `<option value="${esc(x)}">${esc(tv(x))}</option>`).join("")}</select></div></div>
        <label for="ra_f">${t("attach_doc")}</label><input id="ra_f" type="file" accept=".pdf,.doc,.docx,image/jpeg,image/png"><button class="btn p mt">${t("save")}</button><div class="msg" id="ram"></div></form></details>` : ""}
      ${!d.resolutions.length && !off ? `<div class="card">${empty(t("res_none"))}</div>` : ""}<div class="card" style="padding:0;overflow:hidden"${d.resolutions.length ? "" : " hidden"}><div class="scroll"><table class="stack"><thead><tr><th>${t("no")}</th><th>${t("resolution")}</th><th>${t("decision")}</th><th>${t("impl_status")}</th><th>${t("record")}</th></tr></thead><tbody>
      ${d.resolutions.map(r => `<tr><td>${esc(r.number)}<br><small class="muted">${esc(fDate(r.starts_at))}</small></td><td><b>${ut(r.subject)}</b><br><small>${ut(r.text)}</small>${r.moved_by ? `<br><small class="muted">${t("moved_by")}: ${esc(r.moved_by)}${r.seconded_by ? " · " + t("seconded_by") + ": " + esc(r.seconded_by) : ""}</small>` : ""}${r.votes_for != null ? `<br><small class="muted">${t("votes")}: ${r.votes_for}/${r.votes_against ?? 0}/${r.votes_abstain ?? 0}</small>` : ""}</td>
       <td>${pill(/Passed/.test(r.decision) ? "ok" : r.decision === "Rejected" ? "b" : "w", tv(r.decision))}</td><td>${off ? `<select class="ri" data-id="${r.id}" aria-label="${t("impl_status")}">${d.impl_statuses.map(x => `<option value="${esc(x)}"${x === r.impl_status ? " selected" : ""}>${esc(tv(x))}</option>`).join("")}</select>` : esc(tv(r.impl_status))}</td>
       <td><small class="mono" title="${esc(r.hash)}">#${esc(r.hash.slice(0, 10))}</small> v${r.version}<br><button class="rowbtn rh" data-id="${r.id}" type="button">${t("history")}</button>${r.doc_name ? ` · <a href="/api/resolutions/${r.id}/document">${t("document")}</a>` : ""}${off ? ` · <button class="rowbtn re" data-id="${r.id}" type="button">${t("amend")}</button> · <button class="rowbtn rdl" data-id="${r.id}" type="button">${t("remove")}</button>` : ""}</td></tr>`).join("")}</tbody></table></div></div>${d.resolutions.length ? `<p class="demo">${t("hash_note")}</p>` : ""}`;
    const raf = $("#raf"); if (raf) raf.addEventListener("submit", e => { e.preventDefault(); const fd = new FormData(); const g = id => $(id).value.trim();
      fd.append("meeting_id", $("#ra_m").value); fd.append("subject", g("#ra_s")); fd.append("text", g("#ra_t")); fd.append("moved_by", g("#ra_mv")); fd.append("seconded_by", g("#ra_sc")); fd.append("votes_for", g("#ra_vf")); fd.append("votes_against", g("#ra_va")); fd.append("votes_abstain", g("#ra_vb")); fd.append("decision", $("#ra_d").value); fd.append("impl_status", $("#ra_i").value);
      if ($("#ra_f").files[0]) fd.append("file", $("#ra_f").files[0]);
      if (!$("#ra_m").value) return say($("#ram"), false, t("no_meetings"));
      busy(e.target, async () => { try { await api("/api/resolutions", { method: "POST", form: fd }); toast(t("saved")); render(); } catch (err) { say($("#ram"), false, esc(err.message)); } }); });
    box.addEventListener("change", async e => { const s = e.target.closest(".ri"); if (!s) return; const reason = prompt2(t("reason_change")); if (!reason) { render(); return; } try { await api("/api/resolutions/" + s.dataset.id, { method: "PATCH", body: { impl_status: s.value, reason } }); toast(t("saved")); render(); } catch (err) { toast(err.message, true); render(); } });
    box.addEventListener("click", async e => { const dl = e.target.closest(".rdl"); if (dl) { if (!confirm(t("confirm_remove"))) return; const reason = prompt2(t("reason_change")); if (!reason) return; try { await api(`/api/resolutions/${dl.dataset.id}?reason=${encodeURIComponent(reason)}`, { method: "DELETE" }); toast(t("saved")); render(); } catch (err) { toast(err.message, true); } return; } });
    box.addEventListener("click", async e => { const h = e.target.closest(".rh"), a = e.target.closest(".re");
      if (h) { const x = await api(`/api/resolutions/${h.dataset.id}/history`); openDlg(t("history"), `<p class="msg show ${x.chain_valid ? "ok" : "b"}">${x.chain_valid ? t("chain_ok") : t("chain_bad")}</p><ul class="timeline">${x.history.map(v => `<li><b>v${v.version}</b> · ${esc(fDT(v.changed_at))}${v.changed_by ? " · " + esc(v.changed_by) : ""}<br><i>${ut(v.reason)}</i><br>${ut(v.data.subject)} – ${ut(v.data.decision)} – ${esc(v.data.impl_status)}<br><small class="mono">${esc(v.hash)}</small> ${v.valid ? "✓" : "✕"}</li>`).join("")}</ul>`, true); }
      if (a) { const r = d.resolutions.find(x => String(x.id) === a.dataset.id); const b = openDlg(t("amend") + " " + r.number, `<form id="amf"><label for="am_s">${t("subject")}</label><input id="am_s" value="${esc(r.subject)}"><label for="am_t">${t("full_text")}</label><textarea id="am_t">${esc(r.text)}</textarea><label for="am_d">${t("decision")}</label><select id="am_d">${d.decisions.map(x => `<option value="${esc(x)}"${x === r.decision ? " selected" : ""}>${esc(tv(x))}</option>`).join("")}</select><label for="am_r">${t("reason_change")}</label><input id="am_r" maxlength="300"><button class="btn p wide mt">${t("save")}</button><div class="msg" id="amm"></div></form>`);
        $("#amf", b).addEventListener("submit", ev => { ev.preventDefault(); busy(ev.target, async () => { try { await api("/api/resolutions/" + r.id, { method: "PATCH", body: { subject: $("#am_s").value, text: $("#am_t").value, decision: $("#am_d").value, reason: $("#am_r").value } }); dlg.close(); toast(t("saved")); render(); } catch (err) { say($("#amm"), false, esc(err.message)); } }); }); } });
  } else if (RECTAB === "bud") {
    const y0 = store.get("sp_year", ""); const d = await api("/api/budget" + (y0 ? "?year=" + encodeURIComponent(y0) : "")); if (!alive()) return;
    const rec = d.lines.filter(l => l.kind === "receipt"), exp = d.lines.filter(l => l.kind === "expenditure");
    const lt = (rows, k) => !rows.length ? "" : `<table><thead><tr><th>${t("acc_head")}</th><th class="n">₹</th>${off ? "<th></th>" : ""}</tr></thead><tbody>${rows.map(l => `<tr><td>${ut(l.head)}${l.notes ? `<br><small class="muted">${ut(l.notes)}</small>` : ""}</td><td class="n">${rupees(l.amount)}</td>${off ? `<td class="nw"><button class="rowbtn be" data-id="${l.id}" type="button">${t("edit_details")}</button> · <button class="rowbtn bd" data-id="${l.id}" type="button">${t("remove")}</button></td>` : ""}</tr>`).join("")}<tr><td><b>${t("total")}</b></td><td class="n"><b>${rupees(k)}</b></td>${off ? "<td></td>" : ""}</tr></tbody></table>`;
    // Only what this Panchayat has entered: no year menu, totals or tables until there is something to show.
    box.innerHTML = `${d.years.length ? `<div class="mini mb"><label for="yr" style="margin:0">${t("fin_year")}</label><select id="yr">${d.years.map(y => `<option${y === d.year ? " selected" : ""}>${esc(y)}</option>`).join("")}</select></div>` : ""}
      ${d.year ? kpiRow("", kpiIf(d.totals.receipts && rupees(d.totals.receipts), t("receipts")), kpiIf(d.totals.expenditure && rupees(d.totals.expenditure), t("expenditure")), rec.length && exp.length ? kpi(rupees(d.totals.surplus), t("balance")) : "") : ""}
      ${rec.length || exp.length ? `<div class="g2">${rec.length ? `<div class="card"><h3>${t("receipts")}</h3>${lt(rec, d.totals.receipts)}</div>` : ""}${exp.length ? `<div class="card"><h3>${t("expenditure")}</h3>${lt(exp, d.totals.expenditure)}</div>` : ""}</div>` : ""}
      <div class="card mt" style="padding:0;overflow:hidden"${d.funds.length ? "" : " hidden"}><div class="pad"><h3>${t("scheme_funds")}</h3></div><div class="scroll"><table class="stack cmp"><thead><tr><th>${t("scheme")}</th><th class="n">${t("opening")}</th><th class="n">${t("received")}</th><th class="n">${t("spent")}</th><th class="n">${t("balance")}</th>${off ? "<th></th>" : ""}</tr></thead><tbody>${d.funds.map(f => `<tr><td>${esc(f.scheme)}</td><td class="n">${rupees(f.opening)}</td><td class="n">${rupees(f.received)}</td><td class="n">${rupees(f.spent)}</td><td class="n"><b>${rupees(f.balance)}</b></td>${off ? `<td><button class="rowbtn fdl" data-id="${f.id}" type="button">${t("remove")}</button></td>` : ""}</tr>`).join("")}</tbody></table></div></div>
      ${off ? `<div class="g2 mt"><form class="card" id="blf"><h3>${t("add_budget_line")}</h3><div class="g2"><div><label for="bl_y">${t("fin_year")}</label><input id="bl_y" placeholder="2026-27" value="${esc(d.year)}"></div><div><label for="bl_k">${t("type")}</label><select id="bl_k"><option value="receipt">${t("receipts")}</option><option value="expenditure">${t("expenditure")}</option></select></div></div><label for="bl_h">${t("acc_head")}</label><input id="bl_h" maxlength="120"><label for="bl_a">${t("amount_rs")}</label><input id="bl_a" inputmode="decimal"><label for="bl_n">${t("notes")}</label><input id="bl_n" maxlength="300"><button class="btn p mt">${t("save")}</button><div class="msg" id="blm"></div></form>
        <form class="card" id="sff"><h3>${t("record_funds")}</h3><div class="g2"><div><label for="sf_y">${t("fin_year")}</label><input id="sf_y" placeholder="2026-27" value="${esc(d.year)}"></div><div><label for="sf_s">${t("scheme")}</label><input id="sf_s" maxlength="120"></div></div><div class="g3"><div><label for="sf_o">${t("opening")} ₹</label><input id="sf_o" inputmode="decimal" value="0"></div><div><label for="sf_r">${t("received")} ₹</label><input id="sf_r" inputmode="decimal" value="0"></div><div><label for="sf_x">${t("spent")} ₹</label><input id="sf_x" inputmode="decimal" value="0"></div></div><p class="hint">${t("fund_update_hint")}</p><button class="btn p">${t("save")}</button><div class="msg" id="sfm"></div></form></div>` : ""}`;
    const yr = $("#yr"); if (yr) yr.addEventListener("change", e => { store.set("sp_year", e.target.value); render(); });
    const nb = x => parseFloat(String(x).replace(/,/g, ""));
    const blf = $("#blf"); if (blf) blf.addEventListener("submit", e => { e.preventDefault(); const a = nb($("#bl_a").value); if (!(a >= 0)) return say($("#blm"), false, t("v_amount"));
      busy(e.target, async () => { try { await api("/api/budget/lines", { method: "POST", body: { year: $("#bl_y").value.trim(), kind: $("#bl_k").value, head: $("#bl_h").value.trim(), amount: a, notes: $("#bl_n").value.trim() } }); store.set("sp_year", $("#bl_y").value.trim()); toast(t("saved")); render(); } catch (err) { say($("#blm"), false, esc(err.message)); } }); });
    const sff = $("#sff"); if (sff) sff.addEventListener("submit", e => { e.preventDefault(); const o = nb($("#sf_o").value), r = nb($("#sf_r").value), x = nb($("#sf_x").value); if (![o, r, x].every(z => z >= 0)) return say($("#sfm"), false, t("v_amount"));
      busy(e.target, async () => { try { await api("/api/budget/funds", { method: "POST", body: { year: $("#sf_y").value.trim(), scheme: $("#sf_s").value.trim(), opening: o, received: r, spent: x } }); store.set("sp_year", $("#sf_y").value.trim()); toast(t("saved")); render(); } catch (err) { say($("#sfm"), false, esc(err.message)); } }); });
    box.addEventListener("click", async e => { const b = e.target.closest(".bd"), f = e.target.closest(".fdl"), ed = e.target.closest(".be");
      if (ed) { const l = d.lines.find(x => String(x.id) === ed.dataset.id); const dl = openDlg(t("edit_details"), `<form id="bef"><label for="be_k">${t("type")}</label><select id="be_k"><option value="receipt"${l.kind === "receipt" ? " selected" : ""}>${t("receipts")}</option><option value="expenditure"${l.kind === "expenditure" ? " selected" : ""}>${t("expenditure")}</option></select><label for="be_h">${t("acc_head")}</label><input id="be_h" maxlength="120" value="${esc(l.head)}"><label for="be_a">${t("amount_rs")}</label><input id="be_a" inputmode="decimal" value="${l.amount}"><label for="be_n">${t("notes")}</label><input id="be_n" maxlength="300" value="${esc(l.notes || "")}"><button class="btn p wide mt">${t("save")}</button><div class="msg" id="bem"></div></form>`);
        $("#bef", dl).addEventListener("submit", ev => { ev.preventDefault(); const a = nb($("#be_a").value); if (!(a >= 0)) return say($("#bem"), false, t("v_amount"));
          busy(ev.target, async () => { try { await api("/api/budget/lines/" + l.id, { method: "PATCH", body: { kind: $("#be_k").value, head: $("#be_h").value.trim(), amount: a, notes: $("#be_n").value.trim() } }); dlg.close(); toast(t("saved")); render(); } catch (err) { say($("#bem"), false, esc(err.message)); } }); }); return; }
      if (!b && !f) return; if (!confirm(t("confirm_remove"))) return;
      try { await api(b ? "/api/budget/lines/" + b.dataset.id : "/api/budget/funds/" + f.dataset.id, { method: "DELETE" }); toast(t("saved")); render(); } catch (err) { toast(err.message, true); } });
  } else {
    const d = BD || await api("/api/budget"); if (!alive()) return;
    box.innerHTML = `${off ? `<form class="card mb" id="dof"><h3>${t("upload_doc")}</h3><div class="g3"><div><label for="do_c">${t("category")}</label><select id="do_c">${["Budget", "Accounts", "Audit report", "GPDP", "Other"].map(x => `<option value="${x}">${esc(tv(x))}</option>`).join("")}</select></div><div><label for="do_t">${t("title")}</label><input id="do_t" maxlength="150"></div><div><label for="do_y">${t("fin_year")}</label><input id="do_y" placeholder="2026-27"></div></div><label for="do_f">${t("file_types")}</label><input id="do_f" type="file" accept=".pdf,.doc,.docx,image/jpeg,image/png"><button class="btn p mt">${t("upload")}</button><div class="msg" id="dom"></div></form>` : ""}
      ${!d.documents.length && !off ? `<div class="card">${empty(t("doc_none"))}</div>` : ""}<div class="card" style="padding:0;overflow:hidden"${d.documents.length ? "" : " hidden"}><div class="scroll"><table class="stack"><thead><tr><th>${t("title")}</th><th>${t("category")}</th><th>${t("fin_year")}</th><th>${t("uploaded")}</th><th></th></tr></thead><tbody>${d.documents.map(x => `<tr><td>${ut(x.title)}<br><small class="mono muted" title="SHA-256">${esc(x.sha256.slice(0, 16))}…</small></td><td>${esc(tv(x.category))}</td><td>${esc(x.year || "")}</td><td>${esc(fDate(x.uploaded_at))}</td><td class="nw"><a href="/api/documents/${x.id}">${t("download")}</a>${off ? ` · <button class="rowbtn ddl" data-id="${x.id}" type="button">${t("remove")}</button>` : ""}</td></tr>`).join("")}</tbody></table></div></div>`;
    box.addEventListener("click", async e => { const b = e.target.closest(".ddl"); if (!b || !confirm(t("confirm_remove"))) return; try { await api("/api/documents/" + b.dataset.id, { method: "DELETE" }); toast(t("saved")); render(); } catch (err) { toast(err.message, true); } });
    const dof = $("#dof"); if (dof) dof.addEventListener("submit", e => { e.preventDefault(); const f = $("#do_f").files[0]; if (!f) return say($("#dom"), false, t("v_file")); const fd = new FormData(); fd.append("category", $("#do_c").value); fd.append("title", $("#do_t").value.trim()); fd.append("year", $("#do_y").value.trim()); fd.append("file", f);
      busy(e.target, async () => { try { await api("/api/documents", { method: "POST", form: fd }); toast(t("saved")); render(); } catch (err) { say($("#dom"), false, esc(err.message)); } }); });
  }
}
function prompt2(q) { const a = window.prompt ? window.prompt(q) : null; return a && a.trim().length >= 5 ? a.trim() : (a ? (toast(t("v_reason"), true), null) : null); }

// ------------------------------------------------------------------ works & social audit
async function pgWorks(v, alive) {
  if (!ME.gp) { v.innerHTML = needGp(); return; }
  const d = await api("/api/works"); if (!alive()) return;
  const W = d.works, off = ME.role !== "citizen", sanc = W.reduce((a, w) => a + w.sanctioned, 0), spent = W.reduce((a, w) => a + w.spent, 0);
  const stc = s => s === "Completed" ? "ok" : s === "Abandoned" ? "b" : "w";
  v.innerHTML = page(t("n_works"), t("works_sub"), `${W.length ? `${kpiRow("", kpi(W.length, t("works_tracked")), kpiIf(W.filter(w => w.status === "Completed").length, t("ws_Completed")), kpiIf(W.filter(w => w.status === "Ongoing").length, t("ws_Ongoing")), kpiIf(W.filter(w => w.status === "Abandoned").length, t("ws_Abandoned")), sanc ? kpi(rupees(spent), t("spent_of", { s: rupees(sanc) })) : "")}<p class="hint">${t("local_kpi_note")}</p>` : ""}
    ${off ? `<details class="card mb"><summary><b>${t("add_work")}</b></summary><form id="wf" class="mt"><label for="w_n">${t("work_name")}</label><input id="w_n" maxlength="160"><div class="g3"><div><label for="w_s">${t("scheme")}</label><input id="w_s" maxlength="100"></div><div><label for="w_w">${t("ward")}</label><input id="w_w" maxlength="20"></div><div><label for="w_a">${t("agency")}</label><input id="w_a" maxlength="120"></div></div><div class="g3"><div><label for="w_m">${t("sanctioned_rs")}</label><input id="w_m" inputmode="decimal"></div><div><label for="w_sd">${t("start_date")}</label><input id="w_sd" type="date"></div><div><label for="w_ed">${t("end_date")}</label><input id="w_ed" type="date"></div></div><button class="btn p mt">${t("save")}</button><div class="msg" id="wm"></div></form></details>` : ""}
    <div class="g3" data-clamp="4">${W.map(w => `<div class="card"><div>${pill(stc(w.status), t("ws_" + w.status))} ${w.ward ? pill("w", t("ward") + " " + w.ward) : ""}</div><h3 class="mt">${ut(w.name)}</h3><p class="hint">${esc(w.scheme || "")}${w.agency ? " · " + esc(w.agency) : ""}${w.start_date ? "<br>" + esc(w.start_date) + " → " + esc(w.end_date || "…") : ""}</p>
      <div class="rows"><div class="r"><span>${t("progress")}</span>${bar(w.progress, "var(--gr)")}<b>${w.progress}%</b></div><div class="r"><span>${t("spent")}</span>${bar(w.sanctioned ? 100 * w.spent / w.sanctioned : 0, "var(--sf)")}<b>${rupees(w.spent)} / ${rupees(w.sanctioned)}</b></div></div>
      <p class="hint">${w.avg_rating != null ? `<span class="stars">${"★".repeat(Math.round(w.avg_rating))}${"☆".repeat(5 - Math.round(w.avg_rating))}</span> ${w.avg_rating} (${w.ratings})` : t("no_ratings")}</p>
      <div class="mini">${ME.role === "citizen" ? `<button class="btn ${w.my_rating ? "o" : "p"} sm wr" data-id="${w.id}" type="button">${w.my_rating ? t("change_rating") : t("rate_work")}</button>` : `<button class="btn o sm wu" data-id="${w.id}" type="button">${t("update")}</button><button class="rowbtn wdl" data-id="${w.id}" type="button">${t("remove")}</button>`}<button class="rowbtn wfb" data-id="${w.id}" type="button">${t("citizen_feedback")}</button></div></div>`).join("")}</div><div class="card mt"><h3>${t("sa_title")}</h3><p>${t("sa_intro")}</p><ol class="steps">${[1, 2, 3, 4, 5].map(i => `<li>${t("sa_s" + i)}</li>`).join("")}</ol><a class="btn o sm" href="#grievance">${t("sa_cta")}</a></div><div id="offwk"></div>${offLinks("works")}`);
  fillOff("#offwk", offWorks, alive);
  const wf = $("#wf"); if (wf) wf.addEventListener("submit", e => { e.preventDefault(); const a = parseFloat($("#w_m").value || "0"); if (!(a >= 0)) return say($("#wm"), false, t("v_amount"));
    busy(e.target, async () => { try { await api("/api/works", { method: "POST", body: { name: $("#w_n").value.trim(), scheme: $("#w_s").value.trim(), ward: $("#w_w").value.trim(), agency: $("#w_a").value.trim(), sanctioned: a, start_date: $("#w_sd").value, end_date: $("#w_ed").value } }); toast(t("saved")); render(); } catch (err) { say($("#wm"), false, esc(err.message)); } }); });
  v.addEventListener("click", async e => { const r = e.target.closest(".wr"), u = e.target.closest(".wu"), f = e.target.closest(".wfb"), wd = e.target.closest(".wdl");
    if (wd) { if (!confirm(t("confirm_remove"))) return; try { await api("/api/works/" + wd.dataset.id, { method: "DELETE" }); toast(t("saved")); render(); } catch (err) { toast(err.message, true); } return; }
    if (r) { const w = W.find(x => String(x.id) === r.dataset.id); let val = w.my_rating || 0; const b = openDlg(t("rate_work") + ": " + w.name, `<div class="rate">${[1, 2, 3, 4, 5].map(n => `<button type="button" data-v="${n}" aria-label="${n}">★</button>`).join("")}</div><label for="rc">${t("comment")}</label><textarea id="rc" maxlength="500"></textarea><button class="btn p wide mt" id="rgo" type="button">${t("submit")}</button><div class="msg" id="rmm"></div>`);
      const paint = () => $$(".rate button", b).forEach(x => x.classList.toggle("on", +x.dataset.v <= val)); paint(); $(".rate", b).addEventListener("click", ev => { const x = ev.target.closest("button"); if (x) { val = +x.dataset.v; paint(); } });
      $("#rgo").addEventListener("click", async () => { if (!val) return say($("#rmm"), false, t("v_stars")); try { await api(`/api/works/${w.id}/feedback`, { method: "POST", body: { rating: val, comment: $("#rc").value.trim() } }); dlg.close(); toast(t("thanks")); render(); } catch (err) { say($("#rmm"), false, esc(err.message)); } }); }
    if (u) { const w = W.find(x => String(x.id) === u.dataset.id); const b = openDlg(t("update") + ": " + w.name, `<form id="wuf"><label for="u_n">${t("work_name")}</label><input id="u_n" maxlength="160" value="${esc(w.name)}"><div class="g3"><div><label for="u_sc">${t("scheme")}</label><input id="u_sc" maxlength="100" value="${esc(w.scheme || "")}"></div><div><label for="u_w">${t("ward")}</label><input id="u_w" maxlength="20" value="${esc(w.ward || "")}"></div><div><label for="u_a">${t("agency")}</label><input id="u_a" maxlength="120" value="${esc(w.agency || "")}"></div></div><div class="g2"><div><label for="u_m">${t("sanctioned_rs")}</label><input id="u_m" inputmode="decimal" value="${w.sanctioned}"></div><div><label for="u_sd">${t("start_date")}</label><input id="u_sd" type="date" value="${esc(w.start_date || "")}"></div></div><label for="u_p">${t("progress")} %</label><input id="u_p" type="number" min="0" max="100" value="${w.progress}"><label for="u_s">${t("status")}</label><select id="u_s">${d.statuses.map(x => `<option value="${esc(x)}"${x === w.status ? " selected" : ""}>${t("ws_" + x)}</option>`).join("")}</select><label for="u_x">${t("spent")} ₹</label><input id="u_x" inputmode="decimal" value="${w.spent}"><label for="u_e">${t("end_date")}</label><input id="u_e" type="date" value="${esc(w.end_date)}"><button class="btn p wide mt">${t("save")}</button><div class="msg" id="um"></div></form>`);
      $("#wuf", b).addEventListener("submit", ev => { ev.preventDefault(); busy(ev.target, async () => { try { await api("/api/works/" + w.id, { method: "PATCH", body: { progress: parseInt($("#u_p").value, 10), status: $("#u_s").value, spent: parseFloat($("#u_x").value || "0"), end_date: $("#u_e").value, name: $("#u_n").value.trim(), scheme: $("#u_sc").value.trim(), ward: $("#u_w").value.trim(), agency: $("#u_a").value.trim(), sanctioned: parseFloat($("#u_m").value || "0"), start_date: $("#u_sd").value } }); dlg.close(); toast(t("saved")); render(); } catch (err) { say($("#um"), false, esc(err.message)); } }); }); }
    if (f) { const fb = (await api(`/api/works/${f.dataset.id}/feedback`)).feedback; openDlg(t("citizen_feedback"), fb.map(x => `<div class="li"><span><span class="stars">${"★".repeat(x.rating)}${"☆".repeat(5 - x.rating)}</span> <b>${esc(x.name)}</b> <small class="muted">${esc(fDate(x.at))}</small>${x.comment ? "<br>" + ut(x.comment) : ""}</span></div>`).join("") || empty(t("no_ratings"))); } });
}

// ------------------------------------------------------------------ grievances
let SELGRV = store.get("sp_selgrv", null);
const gstCls = s => s === "Resolved" ? "ok" : s === "Rejected" ? "b" : "w";
const catTxt = g => tv(g.category) + (g.category_other ? ": " + g.category_other : "");
const GSTAGES = ["Submitted", "Accepted", "In progress", "Resolved"];
// The citizen's tracker: Submitted → Accepted → In progress → Resolved (a rejected grievance stops at the first step).
const GSTAGE_ACT = { Accepted: "accept", "In progress": "progress", Resolved: "resolve" };
const tracker = (g, click) => `<ol class="stepper gtrack${g.status === "Rejected" ? " rej" : ""}">${GSTAGES.map((x, i) => `<li class="${i < g.stage || (i === g.stage && g.status === "Resolved") ? "done" : i === g.stage ? "on" : ""}">${click && GSTAGE_ACT[x] ? `<button type="button" class="linkbtn gst" data-a="${GSTAGE_ACT[x]}">${t("gs_" + x)}</button>` : t("gs_" + x)}</li>`).join("")}</ol>${g.status === "Rejected" ? `<p class="hint">${pill("b", t("gs_Rejected"))}</p>` : ""}`;
async function pgGrievance(v, alive) {
  if (!ME.gp && ME.role !== "admin") { v.innerHTML = needGp(); return; }
  if (SELGRV) return grievanceDetail(v, SELGRV, alive);
  const off = ME.role !== "citizen";
  if (off) {
    const f = store.get("sp_gf", { status: "", category: "" });
    const d = await api(`/api/grievances?scope=all&status=${encodeURIComponent(f.status)}&category=${encodeURIComponent(f.category)}`); if (!alive()) return;
    v.innerHTML = page(t("n_grievance"), t("grv_off_sub"), `${kpiRow("", ...d.statuses.map(s => kpiIf(d.counts[s] || 0, t("gs_" + s))))}
      <div class="mini mb"><select id="fs" aria-label="${t("status")}"><option value="">${t("all_status")}</option>${d.statuses.map(s => `<option value="${esc(s)}"${s === f.status ? " selected" : ""}>${t("gs_" + s)}</option>`).join("")}</select><select id="fc" aria-label="${t("category")}"><option value="">${t("all_categories")}</option>${d.categories.map(c => `<option value="${esc(c)}"${c === f.category ? " selected" : ""}>${esc(tv(c))}</option>`).join("")}</select></div>
      <div class="card" style="padding:0;overflow:hidden"><div class="scroll"><table class="stack"><thead><tr><th>${t("ref")}</th><th>${t("citizen")}</th><th>${t("grievance")}</th><th>${t("status")}</th><th>${t("progress")}</th></tr></thead><tbody>${d.grievances.map(g => `<tr class="click" data-ref="${esc(g.ref)}"><td><b>${esc(g.ref)}</b><br><small class="muted">${esc(fDate(g.created_at))}</small></td><td>${esc(g.owner)}<br><small>${tel(g.owner_mobile)}</small></td><td><b>${ut(g.subject)}</b> ${g.private ? "🔒" : ""}<br><small>${esc(catTxt(g))}</small>${g.panchayat ? `<br><small class="muted">${esc(g.panchayat)}</small>` : ""}</td><td>${pill(gstCls(g.status), t("gs_" + g.status))}</td><td style="min-width:90px">${bar(g.progress, "var(--ok)")}<small>${g.progress}%</small></td></tr>`).join("") || `<tr><td colspan="5">${empty(t(f.status || f.category ? "no_match" : "no_grievances"))}</td></tr>`}</tbody></table></div></div>`);
    $("#fs").addEventListener("change", e => { store.set("sp_gf", { ...f, status: e.target.value }); render(); });
    $("#fc").addEventListener("change", e => { store.set("sp_gf", { ...f, category: e.target.value }); render(); });
  } else {
    const d = await api("/api/grievances"); if (!alive()) return;
    v.innerHTML = page(t("n_grievance"), t("grv_sub"), `<div class="g2"><form class="card" id="gf"><h3>${t("new_grievance")}</h3><label for="g_c">${t("category")}</label><select id="g_c">${d.categories.map(c => `<option value="${esc(c)}">${esc(tv(c))}</option>`).join("")}</select>
       <div id="g_ob" hidden><label for="g_o">${t("other_specify")}</label><input id="g_o" maxlength="80" placeholder="${esc(t("other_ph"))}"></div>
       <label for="g_s">${t("subject")}</label><input id="g_s" maxlength="150"><label for="g_d">${t("details")}</label><textarea id="g_d" maxlength="3000" placeholder="${esc(t("grv_ph"))}"></textarea>
       <label for="g_p">${t("photo_optional")}</label><input id="g_p" type="file" accept="image/jpeg,image/png" capture="environment">
       <label class="check"><input type="checkbox" id="g_l"> ${t("attach_location")}</label><div class="hint" id="g_lh"></div>
       <label class="check"><input type="checkbox" id="g_pv"> 🔒 ${t("keep_private")}</label><p class="hint">${t("keep_private_hint")}</p>
       <button class="btn p wide mt">${t("submit")}</button><div class="msg" id="gm"></div></form>
      <div class="card"><h3>${t("my_grievances")}</h3>${d.grievances.map(g => `<button class="li btnlike" data-ref="${esc(g.ref)}" type="button"><span><b>${ut(g.subject)}</b> ${g.private ? "🔒" : ""}<br><small class="muted">${esc(g.ref)} · ${esc(catTxt(g))} · ${esc(fDate(g.created_at))}</small>${tracker(g)}${g.status === "Resolved" ? bar(100, "var(--ok)") : g.progress && g.status !== "Rejected" ? bar(g.progress, "var(--ok)") : ""}</span>${pill(gstCls(g.status), t("gs_" + g.status))}</button>`).join("") || empty(t("no_grievances_mine"))}</div></div>`);
    $("#g_c").addEventListener("change", e => { $("#g_ob").hidden = e.target.value !== "Other"; if (e.target.value === "Other") $("#g_o").focus(); if (e.target.value.startsWith("Women")) $("#g_pv").checked = true; });
    let pos = null;
    $("#g_l").addEventListener("change", async e => { const h = $("#g_lh"); if (!e.target.checked) { pos = null; h.textContent = ""; return; } h.textContent = t("getting_location"); pos = await getPos(); h.textContent = pos ? t("location_found") : t("location_failed"); if (!pos) e.target.checked = false; });
    $("#gf").addEventListener("submit", e => { e.preventDefault(); const m = $("#gm"), s = $("#g_s").value.trim(), dd = $("#g_d").value.trim(); if (s.length < 4) return say(m, false, t("v_subject")); if (dd.length < 10) return say(m, false, t("v_details"));
      const oth = $("#g_o").value.trim(); if ($("#g_c").value === "Other" && oth.length < 3) return say(m, false, t("v_other"));
      const fd = new FormData(); fd.append("category", $("#g_c").value); if ($("#g_c").value === "Other") fd.append("category_other", oth); fd.append("subject", s); fd.append("details", dd); if (pos) { fd.append("lat", pos[0]); fd.append("lng", pos[1]); } if ($("#g_pv").checked) fd.append("private", "1"); if ($("#g_p").files[0]) fd.append("photo", $("#g_p").files[0]);
      busy(e.target, async () => { try { const r = await api("/api/grievances", { method: "POST", form: fd }); toast(t("grv_created", { r: r.ref })); SELGRV = r.ref; store.set("sp_selgrv", r.ref); render(); } catch (err) { say(m, false, esc(err.message)); } }); });
  }
  v.addEventListener("click", e => { const b = e.target.closest("[data-ref]"); if (b) { SELGRV = b.dataset.ref; render(); } });
}
async function grievanceDetail(v, ref, alive) {
  let d; try { d = await api("/api/grievances/" + encodeURIComponent(ref)); } catch (e) { SELGRV = null; store.set("sp_selgrv", null); throw e; } if (!alive()) return;
  const g = d.grievance, M = d.messages;
  const kindTxt = m => ({ status: t("gs_" + (m.body || "Submitted")), accept: t("act_accept"), reject: t("act_reject"), progress: t("act_progress") + (m.meta.progress != null ? ` – ${m.meta.progress}%` : ""), funding: t("act_funding") + (m.meta.amount != null ? ` – ${rupees(m.meta.amount)} (${ut(m.meta.source || "")})` : ""), assign: t("act_assign") + (m.meta.assigned_to ? " – " + esc(asg(m.meta.assigned_to)) : ""), resolve: t("act_resolve"), note: t("act_note"), message: "", feedback: t("feedback") + (m.meta.rating ? " " + "★".repeat(m.meta.rating) : ""), reopen: t("reopened") }[m.kind] || m.kind);
  const canDel = d.is_owner && g.delete_until && Date.now() / 1000 < g.delete_until;
  v.innerHTML = page({ ut: g.subject }, `${g.ref} · ${catTxt(g)}`, `<p class="mini"><button class="btn o sm" id="back" type="button">← ${t("back")}</button>${d.is_owner ? `<button class="btn p sm" id="another" type="button">+ ${t("raise_another")}</button>` : ""}${canDel ? `<button class="btn o sm danger" id="gdel" type="button">${t("delete_grievance")} <span id="gdelt"></span></button>` : ""}${ME.role === "admin" && !d.is_owner ? `<button class="btn o sm danger" id="gadel" type="button">🗑 ${t("adm_delete_grv")}</button>` : ""}</p>
    ${d.can_manage ? `<div class="card mb"><h3>${t("take_action")}</h3><div class="tabs inline" id="acts">${["accept", "reject", "progress", "funding", "assign", "resolve", "note"].map((a, i) => `<button data-a="${a}" aria-selected="${i === 0}">${t("act_" + a)}</button>`).join("")}</div><form id="af" class="mt"></form></div>` : ""}
    <div class="card mb"><h3>${t("track_title")}</h3>${tracker(g, d.can_manage)}</div>
    <div class="g2"><div class="card"><div class="mini">${pill(gstCls(g.status), t("gs_" + g.status))} ${g.private ? pill("w", "🔒 " + t("private")) : ""}</div>
      <div class="rows mt"><div class="r"><span>${t("progress")}</span>${bar(g.progress, "var(--ok)")}<b>${g.progress}%</b></div></div>
      <dl class="dl mt"><dt>${t("raised_on")}</dt><dd>${esc(fDT(g.created_at))}</dd>${g.owner ? `<dt>${t("citizen")}</dt><dd>${esc(g.owner)} · ${tel(g.owner_mobile)}</dd>` : ""}<dt>${t("assigned_to")}</dt><dd><b>${esc(asg(g.assigned_to) || t("not_assigned"))}</b></dd><dt>${t("expected_by")}</dt><dd><b>${g.expected_date ? esc(fDate(new Date(g.expected_date + "T17:00:00+05:30").getTime() / 1000)) : ""}</b></dd>
       <dt>${t("funding")}</dt><dd>${g.funding_amount != null ? `${rupees(g.funding_amount)} · ${ut(g.funding_source)}${g.funding_date ? " · " + esc(g.funding_date) : ""}` : `<span class="muted">${t("funding_pending")}</span>`}</dd></dl>
      ${g.lat != null ? `<h4>${t("location")}</h4>${mapBox(g.lat, g.lng)}` : ""}<dl class="dl mt">${g.rating ? `<dt>${t("feedback")}</dt><dd><span class="stars">${"★".repeat(g.rating)}</span> ${ut(g.feedback)}</dd>` : ""}</dl>
      <h4>${t("details")}</h4><p class="pre">${ut(g.details)}</p>${g.has_photo ? `<img class="gimg" id="gimg" alt="${esc(t("photo"))}">` : ""}</div>
     <div class="card"><h3>${t("updates")}</h3><ul class="timeline thread">${M.map(m => `<li class="${m.author_role}${m.internal ? " internal" : ""}"><b>${esc(m.author || "")}</b> <small class="muted">${t("role_" + (m.author_role === "official" ? "official" : "citizen"))} · ${esc(fDT(m.at))}</small>${kindTxt(m) ? `<div class="kind">${kindTxt(m)}${m.internal ? " · " + t("internal_only") : ""}</div>` : ""}${m.body && m.kind !== "status" ? `<div class="pre">${ut(m.body)}</div>` : ""}${m.meta.expected_date ? `<small>${t("expected_by")}: ${esc(m.meta.expected_date)}</small>` : ""}</li>`).join("")}</ul>
      <form id="rf" class="mt"><label for="r_b">${d.can_manage && !d.is_owner ? t("reply_citizen") : t("add_message")}</label><textarea id="r_b" maxlength="2000"></textarea><button class="btn p sm mt">${t("send")}</button><div class="msg" id="rm"></div></form>
      ${d.is_owner && g.status === "Resolved" && !g.rating ? `<form id="fbf" class="mt card soft"><h4>${t("rate_resolution")}</h4><div class="rate">${[1, 2, 3, 4, 5].map(n => `<button type="button" data-v="${n}">★</button>`).join("")}</div><label for="fb_c">${t("comment")}</label><textarea id="fb_c"></textarea><label class="check"><input type="checkbox" id="fb_r"> ${t("reopen")}</label><button class="btn p sm mt">${t("submit")}</button><div class="msg" id="fbm"></div></form>` : ""}</div></div>
`);
  store.set("sp_selgrv", ref);
  $("#back").addEventListener("click", () => { SELGRV = null; store.set("sp_selgrv", null); render(); });
  const an = $("#another"); if (an) an.addEventListener("click", () => { SELGRV = null; store.set("sp_selgrv", null); render(); });
  const ga = $("#gadel"); if (ga) ga.addEventListener("click", async () => {  // administrator: delete any grievance, with a reason the citizen sees
    if (!confirm(t("delete_grievance_q"))) return; const reason = prompt2(t("adm_delete_reason")); if (!reason) return;
    try { await api("/api/grievances/" + encodeURIComponent(g.ref), { method: "DELETE", body: { reason } }); toast(t("grv_deleted") + " · " + t("adm_citizen_told")); SELGRV = null; store.set("sp_selgrv", null); render(); } catch (err) { toast(err.message, true); } });
  const gd = $("#gdel"); if (gd) { const tick = () => { const left = Math.round(g.delete_until - Date.now() / 1000); if (!document.body.contains(gd)) return; if (left <= 0) { gd.remove(); return; }
      $("#gdelt").textContent = `(${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")})`; setTimeout(tick, 1000); }; tick();
    gd.addEventListener("click", async () => { if (!confirm(t("delete_grievance_q"))) return; try { await api("/api/grievances/" + encodeURIComponent(g.ref), { method: "DELETE" }); toast(t("grv_deleted")); SELGRV = null; store.set("sp_selgrv", null); render(); } catch (err) { toast(err.message, true); } }); }
  if (g.has_photo) fetch(`/api/grievances/${encodeURIComponent(g.ref)}/photo`, { credentials: "same-origin" }).then(r => r.ok ? r.blob() : null).then(b => { if (b) $("#gimg").src = URL.createObjectURL(b); });
  $("#rf").addEventListener("submit", e => { e.preventDefault(); const b = $("#r_b").value.trim(); if (!b) return; busy(e.target, async () => { try { await api(`/api/grievances/${encodeURIComponent(g.ref)}/messages`, { method: "POST", body: { body: b } }); render(); } catch (err) { say($("#rm"), false, esc(err.message)); } }); });
  const fbf = $("#fbf"); if (fbf) { let val = 0; const paint = () => $$(".rate button", fbf).forEach(x => x.classList.toggle("on", +x.dataset.v <= val)); $(".rate", fbf).addEventListener("click", ev => { const x = ev.target.closest("button"); if (x) { val = +x.dataset.v; paint(); } });
    fbf.addEventListener("submit", e => { e.preventDefault(); if (!val) return say($("#fbm"), false, t("v_stars")); busy(e.target, async () => { try { await api(`/api/grievances/${encodeURIComponent(g.ref)}/feedback`, { method: "POST", body: { rating: val, comment: $("#fb_c").value.trim(), reopen: $("#fb_r").checked } }); toast(t("thanks")); render(); } catch (err) { say($("#fbm"), false, esc(err.message)); } }); }); }
  if (d.can_manage) {
    const af = $("#af"), F = {
      accept: `<div class="g2"><div><label for="a_as">${t("assigned_to")}</label><input id="a_as" maxlength="100" value="${esc(g.assigned_to)}"></div><div><label for="a_ed">${t("expected_by")}</label><input id="a_ed" type="date"></div></div>`,
      progress: `<div class="g2"><div><label for="a_pr">${t("progress")} %</label><input id="a_pr" type="number" min="0" max="100" value="${g.progress}"></div><div><label for="a_ed">${t("expected_by")}</label><input id="a_ed" type="date"></div></div>`,
      funding: `<div class="g3"><div><label for="a_fa">${t("amount_rs")}</label><input id="a_fa" inputmode="decimal"></div><div><label for="a_fs">${t("fund_source")}</label><input id="a_fs" maxlength="120" placeholder="15th Finance Commission / SFC / MGNREGS…"></div><div><label for="a_fd">${t("sanction_date")}</label><input id="a_fd" type="date"></div></div>`,
      assign: `<label for="a_as">${t("assigned_to")}</label><input id="a_as" maxlength="100" value="${esc(g.assigned_to)}">`, resolve: "", reject: "", note: "",
    };
    const drawA = a => { $$("#acts button").forEach(b => b.setAttribute("aria-selected", b.dataset.a === a)); af.dataset.a = a;
      af.innerHTML = F[a] + `<label for="a_m">${a === "reject" ? t("reason") : a === "resolve" ? t("what_done") : a === "note" ? t("internal_note") : t("message_citizen")}</label><textarea id="a_m" maxlength="2000"></textarea><button class="btn ${a === "reject" ? "o" : "p"} mt">${t("act_" + a)}</button><div class="msg" id="am"></div>`; };
    $("#acts").addEventListener("click", e => { const b = e.target.closest("button[data-a]"); if (b) drawA(b.dataset.a); });
    v.addEventListener("click", e => { const b = e.target.closest(".gst"); if (b) { drawA(b.dataset.a); $("#acts").scrollIntoView({ behavior: "smooth", block: "center" }); } });
    drawA(g.status === "Submitted" ? "accept" : g.status === "Resolved" ? "note" : "progress");
    af.addEventListener("submit", e => { e.preventDefault(); const a = af.dataset.a, q = id => { const el = $(id); return el ? el.value.trim() : ""; };
      const body = { action: a, message: q("#a_m"), assigned_to: q("#a_as"), expected_date: q("#a_ed"), funding_source: q("#a_fs"), funding_date: q("#a_fd") };
      if ($("#a_pr")) body.progress = parseInt($("#a_pr").value, 10); if ($("#a_fa")) body.funding_amount = parseFloat(q("#a_fa"));
      if (a === "funding" && !(body.funding_amount >= 0)) return say($("#am"), false, t("v_amount"));
      busy(af, async () => { try { await api(`/api/grievances/${encodeURIComponent(g.ref)}/action`, { method: "POST", body }); toast(t("saved")); render(); } catch (err) { say($("#am"), false, esc(err.message)); } }); });
  }
}

// ------------------------------------------------------------------ health camps (past, today, upcoming; family registration)
let CAMPTAB = "upcoming";
const hrCta = () => `<div class="card hrcta"><div><h3>🩺 ${t("hr_cta_title")}</h3><p class="hint">${t("hr_cta_sub")}</p></div><div class="cta"><a class="btn p" href="#hrm?v=add">⬆️ ${t("hr_cta_up")}</a><a class="btn o" href="#hrm?v=trends">📈 ${t("hr_cta_charts")}</a><a class="btn o" href="#hrm?v=family">👪 ${t("hr_cta_family")}</a></div></div>`;
async function pgHealth(v, alive) {
  await hrLoadText(); if (!alive()) return;
  if (!ME.gp) { v.innerHTML = page(t("n_health"), "", `${healthTabs("camps")}${hrCta()}${hrCampPrograms()}<div class="card"><p>${t("need_gp")}</p><a class="btn p" href="#panchayat">${t("choose_gp")}</a></div>`); return; }
  const d = await api("/api/camps"); if (!alive()) return;
  const off = ME.role !== "citizen", list = d.camps.filter(c => c.when === CAMPTAB).sort((a, b) => CAMPTAB === "past" ? b.starts_at - a.starts_at : a.starts_at - b.starts_at);
  v.innerHTML = page(t("n_health"), t("health_sub"), `${healthTabs("camps")}${hrCta()}<div id="hvd"></div>${hrCampPrograms()}<div class="tabs inline">${["today", "upcoming", "past"].map(x => `<button data-w="${x}" aria-selected="${CAMPTAB === x}">${t("camp_" + x)} (${d.camps.filter(c => c.when === x).length})</button>`).join("")}</div>
    ${off ? `<details class="card mb mt"><summary><b>${t("add_camp")}</b></summary><form id="cf" class="mt"><div class="g2"><div><label for="c_t">${t("camp_name")}</label><input id="c_t" maxlength="120"></div><div><label for="c_y">${t("camp_type")}</label><select id="c_y">${d.types.map(x => `<option value="${esc(x)}">${esc(tv(x))}</option>`).join("")}</select></div></div>
      <div class="g2"><div><label for="c_o">${t("organiser")}</label><input id="c_o" maxlength="120" placeholder="${esc(t("organiser_ph"))}"></div><div><label for="c_v">${t("venue")}</label><input id="c_v" maxlength="160"></div></div>
      <div class="g3"><div><label for="c_s">${t("starts")}</label><input id="c_s" type="datetime-local"></div><div><label for="c_d">${t("duration_min")}</label><input id="c_d" inputmode="numeric" value="240"></div><div><label for="c_c">${t("capacity")}</label><input id="c_c" inputmode="numeric"></div></div>
      <label for="c_sv">${t("services")}</label><input id="c_sv" maxlength="500"><div class="g2"><div><label for="c_p">${t("contact_phone")}</label><input id="c_p" maxlength="15"></div><div><label for="c_n">${t("notes")}</label><input id="c_n" maxlength="500"></div></div>
      <button class="btn p mt">${t("save")}</button><div class="msg" id="cm"></div></form></details>` : ""}
    <div class="g2 mt">${list.map(c => { const left = c.capacity - c.registered;
      return `<div class="card camp${c.cancelled ? " cancelled" : ""}"><div class="mini">${pill(c.when === "past" ? "w" : "ok", fDate(c.starts_at))} ${pill("w", tv(c.camp_type))} ${c.cancelled ? pill("b", t("cancelled")) : ""}</div><h3 class="mt">${ut(c.title)}</h3>
        <dl class="dl"><dt>${t("organiser")}</dt><dd>${esc(c.organiser)}</dd><dt>${t("venue")}</dt><dd>${esc(c.venue)}</dd><dt>${t("time")}</dt><dd>${esc(fTime(c.starts_at))} – ${esc(fTime(c.ends_at))}</dd>${c.services ? `<dt>${t("services")}</dt><dd>${ut(c.services)}</dd>` : ""}${c.contact_phone ? `<dt>${t("contact_phone")}</dt><dd>${tel(c.contact_phone)}</dd>` : ""}<dt>${t("seats")}</dt><dd>${c.registered} / ${c.capacity}</dd></dl>${c.notes ? `<p class="hint">${ut(c.notes)}</p>` : ""}
        ${c.mine.length ? `<div class="mine"><b>${t("my_registrations")}</b>${c.mine.map(r => `<div class="li"><span>${esc(r.name)} <small class="muted">${t("rel_" + r.relation.replace(/ /g, "_"))}, ${r.age}</small></span><span><span class="token">${esc(r.token)}</span>${c.when !== "past" && !c.cancelled ? ` <button class="rowbtn rx" data-id="${r.id}" type="button">${t("cancel")}</button>` : ""}</span></div>`).join("")}</div>` : ""}
        <div class="mini mt">${c.when !== "past" && !c.cancelled && left > 0 ? `<button class="btn p sm rg" data-id="${c.id}" type="button">${c.mine.length ? t("add_family") : t("register")}</button>` : ""}${!c.cancelled && left <= 0 && c.when !== "past" ? pill("b", t("full")) : ""}${off ? `<button class="btn o sm rl" data-id="${c.id}" type="button">${t("registrations")}</button>${c.when !== "past" && !c.cancelled ? `<button class="rowbtn cc" data-id="${c.id}" type="button">${t("cancel_camp")}</button>` : ""}` : ""}</div></div>`; }).join("") || `<div class="card">${empty(t("no_camps"))}</div>`}</div>`);
  $$(".tabs.inline button", v).forEach(b => b.addEventListener("click", () => { CAMPTAB = b.dataset.w; render(); }));
  api("/api/health/village").then(h => { const el = $("#hvd"); if (!el) return; el.innerHTML = villageHealth(h); }).catch(() => {});
  const cf = $("#cf"); if (cf) { $("#c_s").value = toLocal(Math.ceil(Date.now() / 3600000) * 3600 + 86400 * 2);
    cf.addEventListener("submit", e => { e.preventDefault(); const st = fromLocal($("#c_s").value), cap = parseInt($("#c_c").value, 10); if (isNaN(st)) return say($("#cm"), false, t("v_datetime")); if (!(cap > 0)) return say($("#cm"), false, t("v_capacity"));
      busy(e.target, async () => { try { await api("/api/camps", { method: "POST", body: { title: $("#c_t").value.trim(), camp_type: $("#c_y").value, organiser: $("#c_o").value.trim(), venue: $("#c_v").value.trim(), starts_at: st, duration_minutes: parseInt($("#c_d").value, 10) || 240, capacity: cap, services: $("#c_sv").value.trim(), contact_phone: $("#c_p").value.trim(), notes: $("#c_n").value.trim() } }); toast(t("saved")); render(); } catch (err) { say($("#cm"), false, esc(err.message)); } }); }); }
  v.addEventListener("click", async e => { const rg = e.target.closest(".rg"), rx = e.target.closest(".rx"), rl = e.target.closest(".rl"), cc = e.target.closest(".cc");
    if (rg) registerDlg(d.camps.find(c => String(c.id) === rg.dataset.id));
    if (rx) { try { await api("/api/camps/registrations/" + rx.dataset.id, { method: "DELETE" }); toast(t("cancelled")); render(); } catch (err) { toast(err.message, true); } }
    if (cc) { try { await api(`/api/camps/${cc.dataset.id}/cancel`, { method: "POST" }); toast(t("cancelled")); render(); } catch (err) { toast(err.message, true); } }
    if (rl) { const r = (await api(`/api/camps/${rl.dataset.id}/registrations`)).registrations; const b = openDlg(t("registrations"), `<p class="noprint"><button class="btn o sm" id="pr" type="button">${t("print")}</button></p><table><thead><tr><th>${t("token")}</th><th>${t("name")}</th><th>${t("age")}</th><th>${t("gender")}</th><th>${t("registered_by")}</th><th>${t("attended")}</th></tr></thead><tbody>${r.map(x => `<tr><td>${esc(x.token)}</td><td>${esc(x.name)}</td><td>${x.age}</td><td>${t("g_" + x.gender)}</td><td>${esc(x.registered_by)} <small>${esc(x.mobile)}</small></td><td><button class="rowbtn at" data-id="${x.id}" type="button">${x.attended ? "✓" : "–"}</button></td></tr>`).join("") || `<tr><td colspan="6">${empty(t("none_recorded"))}</td></tr>`}</tbody></table>`, true);
      $("#pr", b).addEventListener("click", () => { try { window.print(); } catch (er) {} });
      b.addEventListener("click", async ev => { const a = ev.target.closest(".at"); if (!a) return; const res = await api(`/api/camps/registrations/${a.dataset.id}/attended`, { method: "POST" }); a.textContent = res.attended ? "✓" : ""; }); } });
}
// Village health dashboard: counts and bars only; report results appear only from HV_MIN_PEOPLE people up.
function villageHealth(h) {
  if (!h.registered && !h.people_with_reports && !h.camps_held) return "";
  const mx = (a) => Math.max(1, ...a);
  const LV = [["Normal", "var(--ok)"], ["Worth noting", "#d4a017"], ["See a doctor soon", "var(--sf)"], ["Urgent", "#c0392b"]];
  const gm = mx(Object.values(h.gender)), am = mx(h.ages.map(x => x[1]));
  return `<div class="card mb"><h3>${t("hv_title")}</h3><p class="hint">${t("hv_hint")}</p>
    ${kpiRow("", kpiIf(h.camps_held, t("hv_camps")), kpiIf(h.registered, t("hv_registered")), kpiIf(h.attended, t("hv_attended")), kpiIf(h.people_with_reports, t("hv_people")))}
    <div class="g2 mt">${h.registered ? `<div><h4>${t("gender")}</h4><div class="rows">${["female", "male", "other"].filter(g => h.gender[g]).map(g => `<div class="r"><span>${t("g_" + g)}</span>${bar(100 * h.gender[g] / gm, g === "female" ? "#c0567a" : "var(--gr)")}<b>${h.gender[g]}</b></div>`).join("")}</div>
      <h4 class="mt">${t("hv_age")}</h4><div class="rows">${h.ages.filter(x => x[1]).map(([b, n]) => `<div class="r"><span>${esc(b)}</span>${bar(100 * n / am, "var(--sf)")}<b>${n}</b></div>`).join("")}</div></div>` : ""}
     <div><h4>${t("hv_levels")}</h4>${h.levels ? `<div class="rows">${h.levels.map((n, i) => `<div class="r"><span>${esc(ht(LV[i][0]))}</span>${bar(100 * n / mx(h.levels), LV[i][1])}<b>${n}</b></div>`).join("")}</div>` : `<p class="hint">${t("hv_too_few")}</p>`}</div></div></div>`;
}
function registerDlg(c) {
  const REL = ["Self", "Spouse", "Son", "Daughter", "Father", "Mother", "Grandparent", "Grandchild", "Sibling", "Other relative"];
  const row = (p = {}) => `<div class="prow"><input class="p_n" placeholder="${esc(t("name"))}" value="${esc(p.name || "")}" maxlength="80" aria-label="${esc(t("name"))}"><input class="p_a" inputmode="numeric" placeholder="${esc(t("age"))}" maxlength="3" aria-label="${esc(t("age"))}"><select class="p_g" aria-label="${esc(t("gender"))}">${["female", "male", "other"].map(g => `<option value="${g}"${p.gender === g ? " selected" : ""}>${t("g_" + g)}</option>`).join("")}</select><select class="p_r" aria-label="${esc(t("relation"))}">${REL.map(r => `<option value="${r}"${p.rel === r ? " selected" : ""}>${t("rel_" + r.replace(/ /g, "_"))}</option>`).join("")}</select><button type="button" class="rowbtn p_x" aria-label="${esc(t("remove"))}">✕</button></div>`;
  const b = openDlg(t("register") + ": " + c.title, `<p class="hint">${t("family_hint", { n: c.capacity - c.registered })}</p><div id="pl">${c.mine.some(r => r.relation === "Self") ? row() : row({ name: ME.name, gender: ME.gender, rel: "Self" })}</div><p><button class="btn o sm" id="padd" type="button">+ ${t("add_person")}</button></p><button class="btn p wide" id="pgo" type="button">${t("register")}</button><div class="msg" id="pm"></div>`, true);
  $("#padd", b).addEventListener("click", () => { if ($$(".prow", b).length >= 10) return; $("#pl", b).insertAdjacentHTML("beforeend", row({ rel: "Spouse" })); });
  $("#pl", b).addEventListener("click", e => { const x = e.target.closest(".p_x"); if (x && $$(".prow", b).length > 1) x.parentElement.remove(); });
  $("#pgo", b).addEventListener("click", () => { const people = $$(".prow", b).map(r => ({ name: $(".p_n", r).value.trim(), age: parseInt($(".p_a", r).value, 10), gender: $(".p_g", r).value, relation: $(".p_r", r).value }));
    if (people.some(p => p.name.length < 2 || !(p.age >= 0 && p.age <= 120))) return say($("#pm"), false, t("v_people"));
    busy(b, async () => { try { const r = await api(`/api/camps/${c.id}/registrations`, { method: "POST", body: { people } }); b.innerHTML = `<div class="receipt"><div class="tick">✓</div><h3>${t("registered")}</h3>${r.registered.map(x => `<p>${esc(x.name)} – <span class="token">${esc(x.token)}</span></p>`).join("")}<p class="hint">${t("token_hint")}</p></div>`; render(); } catch (err) { say($("#pm"), false, esc(err.message)); } }); });
}

// ------------------------------------------------------------------ women empowerment
async function pgWomen(v, alive) {
  if (!ME.gp) { v.innerHTML = needGp(); return; }
  const d = await api("/api/women"); if (!alive()) return;
  const off = ME.role !== "citizen", now = Date.now() / 1000, pw = d.pai_women, tr = d.trend || [], acts = d.activities || [], ls = d.local_schemes || [];
  const dOf = x => fDate(new Date(x + "T10:00:00+05:30").getTime() / 1000);
  const trendCard = tr.length ? `<div class="card mt"><h3>${t("w_trend")}</h3><p class="hint">${t("w_trend_hint")}</p><div class="rows">${tr.map(m => { const q = m.total ? Math.round(100 * m.women / m.total) : 0; return `<div class="r"><span>${esc(fDate(m.starts_at))}<br><small class="muted">${esc(t("k_" + m.kind))}</small></span>${bar(q, "#c0567a")}<b>${q}% (${m.women}/${m.total})</b></div>`; }).join("")}</div></div>` : "";
  const actCard = `<div class="card mt"${acts.length || off ? "" : " hidden"}><h3>${t("w_activities")}</h3>${acts.map(a => `<div class="li"><span><b>${ut(a.title)}</b>${a.kind ? ` · ${esc(a.kind)}` : ""}<br><small class="muted">${a.held_on ? esc(dOf(a.held_on)) : ""}${a.participants ? ` · ${t("w_participants")}: ${a.participants}` : ""}</small>${a.description ? `<br><small>${ut(a.description)}</small>` : ""}</span>${off ? `<button class="rowbtn wad" data-id="${a.id}" type="button">${t("remove")}</button>` : ""}</div>`).join("")}
      ${off ? `<details class="mt"><summary><b>${t("w_add_activity")}</b></summary><form id="waf" class="mt"><div class="g2"><div><label for="wa_t">${t("w_act_title")}</label><input id="wa_t" maxlength="160"></div><div><label for="wa_k">${t("w_act_kind")}</label><input id="wa_k" maxlength="60"></div></div><div class="g2"><div><label for="wa_d">${t("w_act_date")}</label><input id="wa_d" type="date"></div><div><label for="wa_p">${t("w_participants")}</label><input id="wa_p" inputmode="numeric"></div></div><label for="wa_x">${t("w_description")}</label><textarea id="wa_x" maxlength="1000"></textarea><button class="btn p mt">${t("save")}</button><div class="msg" id="wam"></div></form></details>` : ""}</div>`;
  const lsHtml = ls.map(x => `<div class="scheme"><b>${esc(x.name)}</b><small class="muted">${pill("ok", t("ws_by_gp"))}${x.kind ? " · " + esc(x.kind) : ""}</small>${x.description ? `<p>${ut(x.description)}</p>` : ""}${x.eligibility ? `<p><small><b>${t("ws_eligibility")}:</b> ${esc(x.eligibility)}</small></p>` : ""}${x.benefit ? `<p><small><b>${t("ws_benefit")}:</b> ${esc(x.benefit)}</small></p>` : ""}${x.how_to_apply ? `<p><small><b>${t("ws_apply")}:</b> ${esc(x.how_to_apply)}</small></p>` : ""}${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${t("official_site")} ↗</a>` : ""}${off ? ` <button class="rowbtn wsd" data-id="${x.id}" type="button">${t("remove")}</button>` : ""}</div>`).join("");
  const wsForm = off ? `<details class="mt"><summary><b>${t("w_add_scheme")}</b></summary><form id="wsf" class="mt"><div class="g2"><div><label for="ws_n">${t("ws_name")}</label><input id="ws_n" maxlength="160"></div><div><label for="ws_k">${t("ws_kind")}</label><input id="ws_k" maxlength="60"></div></div><label for="ws_d">${t("w_description")}</label><textarea id="ws_d" maxlength="1000"></textarea><div class="g2"><div><label for="ws_e">${t("ws_eligibility")}</label><input id="ws_e" maxlength="500"></div><div><label for="ws_b">${t("ws_benefit")}</label><input id="ws_b" maxlength="500"></div></div><div class="g2"><div><label for="ws_a">${t("ws_apply")}</label><input id="ws_a" maxlength="500"></div><div><label for="ws_u">${t("ws_link")}</label><input id="ws_u" type="url" maxlength="300" placeholder="https://"></div></div><button class="btn p mt">${t("save")}</button><div class="msg" id="wsm"></div></form></details>` : "";
  v.innerHTML = page(t("n_women"), t("women_sub"), `<div class="g3"><div class="card center"><small>${t("theme8")} · ${esc(PAIV.latest.name)}</small><div class="ring" style="--v:${pw ? pw.score : 0};--c:${scoreCol(pw && pw.score)}"><div><b>${num(pw && pw.score)}</b><small>/100</small></div></div>${pw ? pill(gradeCls(pw.grade), pw.grade) : ""}<p class="hint">${t("block_avg")}: ${num(d.block_avg)} · ${t("district_avg")}: ${num(d.district_avg)}</p></div>
     ${(() => { const r = kpiRow("one", kpiIf(d.women_share != null && d.attendance ? d.women_share + "%" : null, t("women_share_gs")), kpiIf(d.mahila_held, t("mahila_held")), d.women_grievances ? kpi(d.women_grievances_resolved + " / " + d.women_grievances, t("women_grv_resolved")) : ""); return r ? `<div class="card"><h3>${t("participation")}</h3>${r}</div>` : ""; })()}
     <div class="card help"><h3>${t("helplines")}</h3>${d.helplines.map(h => `<div class="li"><span>${esc(tv(h.name))}</span><a class="btn s sm" href="tel:${esc(h.number)}">${esc(h.number)}</a></div>`).join("")}<p class="hint">${t("private_grievance_hint")}</p><a class="btn o sm" href="#grievance">${t("raise_private")}</a></div></div><div id="offw"></div>
    <div class="g2 mt"${d.mahila_sabhas.length || d.trainings.length || off ? "" : " hidden"}><div class="card"${d.mahila_sabhas.length || off ? "" : " hidden"}><h3>${t("mahila_sabhas")}</h3>${d.mahila_sabhas.map(m => `<div class="li"><span><b>${esc(mT(m))}</b><br><small class="muted">${esc(fDT(m.starts_at))} · ${esc(m.venue)}</small></span>${pill(m.starts_at > now ? "ok" : "w", m.starts_at > now ? t("upcoming") : t("held"))}</div>`).join("")}${off ? `<p><a class="btn o sm" href="#desk">${t("schedule_mahila")}</a></p>` : ""}</div>
     <div class="card"${d.trainings.length ? "" : " hidden"}><h3>${t("trainings")}</h3>${d.trainings.map(c => `<div class="li"><span><b>${ut(c.title)}</b><br><small class="muted">${esc(tv(c.camp_type))} · ${esc(fDT(c.starts_at))} · ${esc(c.venue)}</small></span><a class="btn p sm" href="#health">${t("register")}</a></div>`).join("")}</div></div>
    <div class="card mt"${d.shgs.length || off ? "" : " hidden"}><h3>${t("shg_directory")}</h3>${kpiRow("", kpiIf(d.shgs.length, t("shgs")), kpiIf(d.shg_members, t("shg_members")), kpiIf(d.shgs.filter(s => s.bank_linked).length, t("bank_linked")))}
      <div class="scroll"${d.shgs.length ? "" : " hidden"}><table class="stack"><thead><tr><th>${t("shg")}</th><th>${t("activity")}</th><th class="n">${t("members")}</th><th>${t("leader")}</th><th>${t("products")}</th>${off ? "<th></th>" : ""}</tr></thead><tbody>${d.shgs.map(s => `<tr><td><b>${esc(s.name)}</b>${s.formed_year ? `<br><small class="muted">${t("since")} ${s.formed_year}</small>` : ""}${s.bank_linked ? " " + pill("ok", t("bank_linked")) : ""}</td><td>${ut(s.activity)}</td><td class="n">${s.members}</td><td>${esc(s.leader)}${s.contact ? `<br>${tel(s.contact)}` : ""}</td><td>${esc(s.products)}</td>${off ? `<td><button class="rowbtn sd" data-id="${s.id}" type="button">${t("remove")}</button></td>` : ""}</tr>`).join("")}</tbody></table></div>
      ${off ? `<details class="mt"><summary><b>${t("add_shg")}</b></summary><form id="shf" class="mt"><div class="g3"><div><label for="s_n">${t("shg")}</label><input id="s_n" maxlength="120"></div><div><label for="s_a">${t("activity")}</label><input id="s_a" maxlength="160"></div><div><label for="s_m">${t("members")}</label><input id="s_m" inputmode="numeric"></div></div><div class="g3"><div><label for="s_l">${t("leader")}</label><input id="s_l" maxlength="80"></div><div><label for="s_c">${t("contact_phone")}</label><input id="s_c" maxlength="15"></div><div><label for="s_y">${t("formed_year")}</label><input id="s_y" inputmode="numeric"></div></div><label for="s_p">${t("products")}</label><input id="s_p" maxlength="300"><label class="check"><input type="checkbox" id="s_b"> ${t("bank_linked")}</label><button class="btn p mt">${t("save")}</button><div class="msg" id="sm"></div></form></details>` : ""}</div>
    ${trendCard}${actCard}
    <div class="card mt"><h3>${t("schemes")}</h3><div class="g2" data-clamp="3">${lsHtml}${d.schemes.map(s => `<div class="scheme"><b>${esc(tv(s.name))}</b><small class="muted">${esc(tv(s.by))}</small><p>${esc(tv(s.what))}</p><a href="${esc(s.url)}" target="_blank" rel="noopener">${t("official_site")} ↗</a></div>`).join("")}</div>${wsForm}<p class="demo">${t("schemes_note")}</p></div>`);
  fillOff("#offw", offWomen, alive);
  const waf = $("#waf"); if (waf) waf.addEventListener("submit", e => { e.preventDefault();
    busy(e.target, async () => { try { await api("/api/women/activities", { method: "POST", body: { title: $("#wa_t").value.trim(), kind: $("#wa_k").value.trim(), held_on: $("#wa_d").value, participants: parseInt($("#wa_p").value || "0", 10) || 0, description: $("#wa_x").value.trim() } }); toast(t("saved")); render(); } catch (err) { say($("#wam"), false, esc(err.message)); } }); });
  const wsf = $("#wsf"); if (wsf) wsf.addEventListener("submit", e => { e.preventDefault();
    busy(e.target, async () => { try { await api("/api/women/schemes", { method: "POST", body: { name: $("#ws_n").value.trim(), kind: $("#ws_k").value.trim(), description: $("#ws_d").value.trim(), eligibility: $("#ws_e").value.trim(), benefit: $("#ws_b").value.trim(), how_to_apply: $("#ws_a").value.trim(), url: $("#ws_u").value.trim() } }); toast(t("saved")); render(); } catch (err) { say($("#wsm"), false, esc(err.message)); } }); });
  const shf = $("#shf"); if (shf) shf.addEventListener("submit", e => { e.preventDefault(); const y = $("#s_y").value.trim();
    busy(e.target, async () => { try { await api("/api/shgs", { method: "POST", body: { name: $("#s_n").value.trim(), activity: $("#s_a").value.trim(), members: parseInt($("#s_m").value || "0", 10), leader: $("#s_l").value.trim(), contact: $("#s_c").value.trim(), formed_year: y ? parseInt(y, 10) : null, bank_linked: $("#s_b").checked, products: $("#s_p").value.trim() } }); toast(t("saved")); render(); } catch (err) { say($("#sm"), false, esc(err.message)); } }); });
  v.addEventListener("click", async e => { const b = e.target.closest(".sd"), a = e.target.closest(".wad"), w = e.target.closest(".wsd"); if (!b && !a && !w) return; if (!confirm(t("confirm_remove"))) return;
    try { await api(b ? "/api/shgs/" + b.dataset.id : a ? "/api/women/activities/" + a.dataset.id : "/api/women/schemes/" + w.dataset.id, { method: "DELETE" }); toast(t("saved")); render(); } catch (err) { toast(err.message, true); } });
}

// ------------------------------------------------------------------ officials' desk: schedule, run meeting, photos (automatic headcount), minutes
let DESKMEET = null, codeT = null;
async function pgDesk(v, alive) {
  const adm = ME.role === "admin";  // the administrator sees and runs the meetings of every panchayat here
  if (!ME.gp && !adm) { v.innerHTML = needGp(); return; }
  clearInterval(codeT);
  const d = await api(adm ? "/api/meetings?all=1" : "/api/meetings"); if (!alive()) return;
  const mPlace = m => adm && m.gp_name ? ` · ${m.gp_name}, ${m.block}, ${m.district}` : "";
  const ms = d.meetings.filter(m => adm || m.status !== "completed" || m.ends_at > Date.now() / 1000 - 86400 * 30).sort((a, b) => a.starts_at - b.starts_at);
  if (!DESKMEET || !ms.some(m => m.id === DESKMEET)) { const live = ms.find(m => m.status === "live"); DESKMEET = live ? live.id : (ms[0] || {}).id || null; }
  v.innerHTML = page(t("n_desk"), t("desk_sub"), `<div class="g2"><div class="card"><h3>${t("run_meeting")}</h3><div class="mini"><select id="dm" aria-label="${t("meeting")}">${ms.map(m => `<option value="${m.id}"${m.id === DESKMEET ? " selected" : ""}>${esc(fDT(m.starts_at))} · ${esc(mT(m))}${esc(mPlace(m))} (${t(m.status)})</option>`).join("") || `<option value="">${t("no_meetings")}</option>`}</select></div><div id="live" class="mt"></div></div>
    <form class="card" id="mf"><h3>${t("schedule_meeting")}</h3><div class="g2"><div><label for="m_k">${t("type")}</label><select id="m_k"><option value="gram">${t("k_gram")}</option><option value="special">${t("k_special")}</option><option value="mahila">${t("k_mahila")}</option></select></div><div><label for="m_o">${t("occasion")}</label><input id="m_o" maxlength="80" placeholder="${esc(t("occasion_ph"))}"></div></div>
      <div class="g2"><div><label for="m_v">${t("venue")}</label><input id="m_v" maxlength="160"></div><div><label for="m_w">${t("ward")}</label><input id="m_w" maxlength="20"></div></div>
      <div class="g2"><div><label for="m_c">${t("chairperson")}</label><input id="m_c" maxlength="80"></div><div><label for="m_dp">${t("departments")}</label><input id="m_dp" maxlength="300"></div></div>
      <label>${t("agenda")}</label><div class="chips">${d.agenda_subjects.map((x, i) => `<label><input type="checkbox" value="${esc(x)}"${i === 0 ? " checked" : ""}> ${esc(tv(x))}</label>`).join("")}</div>
      <label for="m_n">${t("agenda_other")}</label><textarea id="m_n" maxlength="1000"></textarea>
      <div class="g3"><div><label for="m_s">${t("starts")}</label><input id="m_s" type="datetime-local"></div><div><label for="m_d">${t("duration_min")}</label><input id="m_d" inputmode="numeric" value="120"></div><div><label for="m_q">${t("quorum")}</label><input id="m_q" inputmode="numeric" placeholder="${esc(t("quorum_auto"))}"></div></div>
      <div class="hint" id="m_nt"></div><div class="mini mt"><button class="btn o sm" type="button" id="m_geo">${t("use_location")}</button><span class="hint" id="m_gt">${t("venue_location_hint")}</span></div>
      <button class="btn p mt">${t("create_meeting")}</button><div class="msg" id="mm"></div></form></div>
    <div class="card mt" id="ntc"><h3>${t("nt_title")}</h3><p class="hint">${t("nt_hint")}</p><div class="g2"><form id="ntf">
      <label for="nt_sc">${t("nt_who")}</label>${ME.role === "admin" ? `<select id="nt_sc"><option value="village">${t("nt_scope_village")}</option><option value="block">${t("nt_scope_block")}</option><option value="district">${t("nt_scope_district")}</option></select>` : `<input id="nt_sc" value="village" hidden>`}<div class="hint" id="nt_place"></div>
      <label for="nt_t">${t("nt_subject")}</label><input id="nt_t" maxlength="160"><label for="nt_b">${t("nt_message")}</label><textarea id="nt_b" maxlength="1500"></textarea><label for="nt_ev">${t("nt_event_at")}</label><input id="nt_ev" type="datetime-local"><div class="hint">${t("nt_event_hint")}</div>
      <label for="nt_m">${t("nt_meeting")}</label><select id="nt_m"><option value="">${t("nt_no_meeting")}</option>${ms.filter(m => m.ends_at > Date.now() / 1000 && (!m.gp_id || !ME.gp || m.gp_id === ME.gp.id)).map(m => `<option value="${m.id}">${esc(fDT(m.starts_at))} · ${esc(mT(m))}</option>`).join("")}</select><div class="hint">${t("nt_meeting_hint")}</div>
      <fieldset class="mt"><legend><b>${t("nt_send_by")}</b></legend><label class="check"><input type="checkbox" checked disabled> ${t("nt_banner_always")}</label>
      <label class="check"><input type="checkbox" id="nt_e" checked> ${t("nt_email")}</label><div class="hint" id="nt_info"></div>
      <label class="check"><input type="checkbox" id="nt_s"> ${t("nt_sms")}</label><div class="hint" id="nt_sinfo"></div>
      <label class="check"><input type="checkbox" id="nt_w"> ${t("nt_wa_send")}</label><div class="hint" id="nt_winfo"></div></fieldset>
      <button class="btn p mt">${t("nt_send")}</button><div class="msg" id="ntm"></div></form>
      <div><h4>${t("nt_list")}</h4><div id="ntl">${t("loading")}</div></div></div></div>
    <div class="card mt" id="vroll" hidden><h3>${t("voter_roll")}</h3><p class="hint">${t("voter_roll_sub")}</p><div id="vrl">${t("loading")}</div>
      <form id="vrf" class="mini mt" hidden><input id="vr_f" type="file" accept=".csv,text/csv" aria-label="${esc(t("voter_roll"))}"><button class="btn o sm">${t("upload")}</button></form><div class="msg" id="vrm"></div></div>`);
  // The ward voter list (CSV) is no longer asked for: officials upload a photo of the signed paper attendance sheet
  // inside "Run this meeting" instead. The card only appears when an older list exists, so it can be removed.
  const loadRoll = async () => { try { const r = await api("/api/voter-roll"); if (!alive()) return; $("#vroll").hidden = !r.wards.length;
      $("#vrl").innerHTML = r.wards.length ? `<div class="kpis">${kpi(num(r.total, 0), t("voters"))}${kpi(r.wards.length, t("wards"))}</div>` + r.wards.map(w => `<div class="li"><span><b>${t("ward")} ${esc(w.ward)}</b> · ${t("voters_n", { n: num(w.n, 0) })}<br><small class="muted">${esc(fDT(w.at))}</small></span><button class="rowbtn vrd" data-w="${esc(w.ward)}" type="button">${t("remove")}</button></div>`).join("") : empty(t("no_roll")); } catch (e) { $("#vrl").innerHTML = ""; } };
  loadRoll();
  const waText = x => "https://wa.me/?text=" + encodeURIComponent(x.title + (x.body ? "\n\n" + x.body : ""));
  const loadNotices = async () => { try { const r = await api("/api/announcements?scope=" + encodeURIComponent($("#nt_sc").value)); if (!alive()) return;
      $("#nt_place").textContent = t("nt_goes_to", { p: r.scope_label || "" }) + (r.officials ? " · " + t("nt_includes_officials", { n: num(r.officials, 0) }) : "");
      $("#nt_info").innerHTML = r.email_available ? t("nt_email_info", { n: num(r.email_recipients, 0) }) : `<span style="color:var(--warn)">${t("nt_email_off")}</span>`;
      $("#nt_sinfo").innerHTML = r.sms_available ? t("nt_sms_info", { n: num(r.sms_recipients, 0) }) : `<span style="color:var(--warn)">${t("nt_sms_off")}</span>`;
      $("#nt_winfo").innerHTML = r.whatsapp_available ? t("nt_wa_info", { n: num(r.sms_recipients, 0) }) : `<span style="color:var(--warn)">${t("nt_wa_off")}</span>`;
      $("#ntl").innerHTML = r.announcements.length ? r.announcements.map(x => `<div class="li"><span><b>${ut(x.title)}</b>${x.body ? `<br><small>${ut(x.body).replace(/\n/g, "<br>")}</small>` : ""}<br><small class="muted">${x.event_at ? "📅 " + esc(fDT(x.event_at)) + " · " : ""}${esc(fDT(x.created_at))}${x.by_name ? " · " + esc(x.by_name) : ""}${x.scope && x.scope !== "village" ? " · " + t("nt_scope_" + x.scope) : ""}${x.emailed ? " · " + t("nt_emailed", { n: x.emailed }) : ""}${x.smsed ? " · " + t("nt_smsed", { n: x.smsed }) : ""}${x.whatsapped ? " · " + t("nt_wa_sent", { n: x.whatsapped }) : ""}</small></span><span class="nw"><a class="btn o sm" href="${waText(x)}" target="_blank" rel="noopener">${t("nt_whatsapp")}</a> <button class="rowbtn ntd" data-id="${x.id}" type="button">${t("remove")}</button></span></div>`).join("") : empty(t("nt_none")); } catch (e) { $("#ntl").innerHTML = ""; } };
  loadNotices();
  $("#nt_sc").addEventListener("change", () => loadNotices());
  $("#nt_m").addEventListener("change", e => { const m = ms.find(x => String(x.id) === e.target.value); if (!m) return;
    $("#nt_t").value = mT(m) + " – " + fDT(m.starts_at); $("#nt_ev").value = toLocal(m.starts_at);
    $("#nt_b").value = [mT(m), fDT(m.starts_at), m.venue, (m.agenda_items || []).map(x => tv(x)).join(", ")].filter(Boolean).join("\n"); });
  $("#ntf").addEventListener("submit", e => { e.preventDefault(); const m = $("#nt_m").value;
    const ev = fromLocal($("#nt_ev").value);
    busy(e.target, async () => { try { const r = await api("/api/announcements", { method: "POST", body: { title: $("#nt_t").value.trim(), body: $("#nt_b").value.trim(), meeting_id: m ? +m : null, email: $("#nt_e").checked, sms: $("#nt_s").checked, whatsapp: $("#nt_w").checked, scope: $("#nt_sc").value, event_at: isNaN(ev) ? null : ev } });
      say($("#ntm"), true, t("nt_sent") + " " + t("nt_banner_note") + (r.emailed ? " " + t("nt_emailed", { n: r.emailed }) : "") + (r.failed ? " " + t("nt_failed", { n: r.failed }) + (r.email_error ? `<br><small>${esc(r.email_error)}</small>` : "") : "")
        + ($("#nt_e").checked && !r.email_available ? `<br><span style="color:var(--warn)">${t("nt_email_off")}</span>` : $("#nt_e").checked && !r.recipients ? "<br>" + t("nt_no_recipients") : "")
        + (r.smsed ? "<br>" + t("nt_smsed", { n: r.smsed }) : "") + (r.sms_failed ? "<br>" + t("nt_sms_failed", { n: r.sms_failed }) + (r.sms_error ? ` <small>${esc(r.sms_error)}</small>` : "") : "")
        + (r.sms_skipped ? `<br><span style="color:var(--warn)">${t("nt_sms_skipped", { n: r.sms_skipped, m: r.sms_daily_limit })}</span>` : "")
        + ($("#nt_s").checked && !r.sms_available ? `<br><span style="color:var(--warn)">${t("nt_sms_off")}</span>` : "")
        + (r.whatsapped ? "<br>" + t("nt_wa_sent", { n: r.whatsapped }) : "") + (r.wa_failed ? "<br>" + t("nt_wa_failed", { n: r.wa_failed }) + (r.wa_error ? ` <small>${esc(r.wa_error)}</small>` : "") : "")
        + ($("#nt_w").checked && !r.whatsapp_available ? `<br><span style="color:var(--warn)">${t("nt_wa_off")}</span>` : "")
        + (r.wa_skipped ? `<br><span style="color:var(--warn)">${t("nt_wa_skipped", { n: r.wa_skipped, m: r.wa_daily_limit })}</span>` : "")
        + (r.email_skipped ? `<br><span style="color:var(--warn)">${t("nt_email_skipped", { n: r.email_skipped, m: r.email_cap })}</span>` : "")
        + (r.officials ? "<br><small>" + t("nt_includes_officials", { n: num(r.officials, 0) }) + "</small>" : ""));
      $("#nt_t").value = ""; $("#nt_b").value = ""; $("#nt_m").value = ""; $("#nt_ev").value = ""; NB.at = 0; loadNotices(); noticeWatch(); } catch (err) { say($("#ntm"), false, esc(err.message)); } }); });
  $("#ntc").addEventListener("click", async e => { const b = e.target.closest(".ntd"); if (!b || !confirm(t("confirm_remove"))) return; try { await api("/api/announcements/" + b.dataset.id, { method: "DELETE" }); loadNotices(); } catch (err) { toast(err.message, true); } });
  $("#vrf").addEventListener("submit", e => { e.preventDefault(); const f = $("#vr_f").files[0]; if (!f) return; const fd = new FormData(); fd.append("file", f);
    busy(e.target, async () => { try { const r = await api("/api/voter-roll", { method: "POST", form: fd }); say($("#vrm"), true, t("roll_added", { n: num(r.added, 0), s: num(r.skipped, 0) })); loadRoll(); } catch (err) { say($("#vrm"), false, esc(err.message)); } }); });
  $("#vroll").addEventListener("click", async e => { const b = e.target.closest(".vrd"); if (!b) return; try { await api("/api/voter-roll?ward=" + encodeURIComponent(b.dataset.w), { method: "DELETE" }); loadRoll(); } catch (err) { toast(err.message, true); } });
  $("#m_s").value = toLocal(Math.ceil(Date.now() / 3600000) * 3600 + 86400 * 8);
  const nt = () => { const s = fromLocal($("#m_s").value); if (isNaN(s)) return; const dd = (s - Date.now() / 1000) / 86400; const el = $("#m_nt"); el.textContent = dd < 7 ? t("notice_warn", { d: num(Math.max(0, dd), 1) }) : t("notice_ok", { d: Math.floor(dd) }); el.style.color = dd < 7 ? "var(--warn)" : "var(--ok)"; };
  $("#m_s").addEventListener("input", nt); nt();
  let geo = null; $("#m_geo").addEventListener("click", async () => { $("#m_gt").textContent = t("getting_location"); geo = await getPos(); $("#m_gt").innerHTML = geo ? t("location_found") + " " + mapLink(geo[0], geo[1]) : t("location_failed"); });
  $("#mf").addEventListener("submit", e => { e.preventDefault(); const s = fromLocal($("#m_s").value), q = $("#m_q").value.trim(), m = $("#mm"); if (isNaN(s)) return say(m, false, t("v_datetime"));
    const body = { kind: $("#m_k").value, occasion: $("#m_o").value.trim(), venue: $("#m_v").value.trim(), ward: $("#m_w").value.trim(), chairperson: $("#m_c").value.trim(), departments: $("#m_dp").value.trim(), agenda_items: $$("#mf .chips input:checked").map(i => i.value), agenda_notes: $("#m_n").value.trim(), starts_at: s, duration_minutes: parseInt($("#m_d").value, 10) || 120 };
    if (q) body.quorum = parseInt(q, 10); if (geo) { body.venue_lat = geo[0]; body.venue_lng = geo[1]; }
    busy(e.target, async () => { try { const r = await api("/api/meetings", { method: "POST", body }); DESKMEET = r.id; toast(t("saved")); render(); } catch (err) { say(m, false, esc(err.message)); } }); });
  $("#dm").addEventListener("change", e => { DESKMEET = +e.target.value; render(); });
  if (DESKMEET) liveBox($("#live"), DESKMEET, alive);
}
// Each meeting photo shows its count (and the official's checked count), when it was taken and where.
const photoCap = p => `<b>${p.person_count} ${t("people")}</b>${p.manual_count != null && p.auto_count !== p.manual_count ? ` <small class="muted">(${t("ph_auto_was", { n: p.auto_count })})</small>` : ""}`
  + `<br><small>🕒 ${esc(fDT(p.taken_at || p.uploaded_at))}${p.taken_at ? "" : " (" + t("ph_upload_time") + ")"}</small>`
  + `<br><small>📍 ${p.lat != null ? `${Number(p.lat).toFixed(5)}, ${Number(p.lng).toFixed(5)} · ${mapLink(p.lat, p.lng)}${p.loc_source === "device" ? " · " + t("ph_loc_phone") : ""}` : t("ph_loc_none")}</small>`
  + (p.manual_note ? `<br><small class="muted">✔ ${esc(p.manual_note)}</small>` : "");
const photoActs = p => ME && ME.role !== "citizen" ? `<div class="mini"><button class="rowbtn pcnt" type="button" data-id="${p.id}" data-n="${p.person_count}">${t("ph_check")}</button><button class="rowbtn pdel" type="button" data-id="${p.id}">${t("remove")}</button></div>` : "";
function loadPhotos(root) {
  $$("img[data-pid]", root).forEach(async img => { if (img.src) return; try { const r = await fetch("/api/photos/" + img.dataset.pid + (img.dataset.thumb ? "?thumb=1" : ""), { credentials: "same-origin" }); if (r.ok) img.src = URL.createObjectURL(await r.blob()); } catch (e) {} });
}
function bindPhotos(root, reload) {
  root.addEventListener("click", async e => {
    const im = e.target.closest("img[data-pid]"), c = e.target.closest(".pcnt"), d = e.target.closest(".pdel");
    if (im) { const b = openDlg(t("proof_photos"), `<img class="gimg" alt="" id="bigph">`, true); try { const r = await fetch("/api/photos/" + im.dataset.pid, { credentials: "same-origin" }); if (r.ok) $("#bigph", b).src = URL.createObjectURL(await r.blob()); } catch (er) {} return; }
    if (c) { const b = openDlg(t("ph_check"), `<form id="pcf"><p class="hint">${t("ph_check_hint")}</p><label for="pc_n">${t("ph_right_count")}</label><input id="pc_n" inputmode="numeric" value="${esc(c.dataset.n)}"><label for="pc_r">${t("ph_reason")}</label><input id="pc_r" maxlength="300"><button class="btn p mt">${t("save")}</button><div class="msg" id="pcm"></div></form>`);
      $("#pcf", b).addEventListener("submit", ev => { ev.preventDefault(); const n = parseInt($("#pc_n").value, 10), r = $("#pc_r").value.trim(); if (!(n >= 0)) return say($("#pcm"), false, t("ph_bad_count")); if (r.length < 3) return say($("#pcm"), false, t("ph_need_reason"));
        busy(ev.target, async () => { try { await api(`/api/photos/${c.dataset.id}/count`, { method: "PATCH", body: { count: n, note: r } }); dlg.close(); toast(t("saved")); reload(); } catch (err) { say($("#pcm"), false, esc(err.message)); } }); }); return; }
    if (d) { if (!confirm(t("confirm_remove"))) return; try { await api("/api/photos/" + d.dataset.id, { method: "DELETE" }); toast(t("saved")); reload(); } catch (err) { toast(err.message, true); } }
  });
}
function getPos2() { return new Promise(res => { if (!navigator.geolocation) return res(null); navigator.geolocation.getCurrentPosition(p => res({ lat: +p.coords.latitude.toFixed(6), lng: +p.coords.longitude.toFixed(6), acc: Math.round(p.coords.accuracy || 0) }), () => res(null), { enableHighAccuracy: true, timeout: 8000, maximumAge: 120000 }); }); }
async function liveBox(box, id, alive) {
  const m = await api("/api/meetings/" + id); if (!alive()) return;
  const live = m.status === "live", started = m.status !== "upcoming";
  box.innerHTML = `${m.created_by ? `<p class="hint">${t("created_by")}: <b>${esc(m.created_by)}</b></p>` : ""}${live ? `<div class="disp"><small>${t("show_code")}</small><div class="c" id="code">--- ---</div><div class="bar"><i id="cbar"></i></div><small id="cleft"></small></div>` : `<p class="empty">${m.status === "upcoming" ? t("code_after_start", { d: esc(fDT(m.starts_at)) }) : t("meeting_ended")}</p>`}
    <div class="kpis mt">${kpi(m.checkins, t("checkins"))}${kpi(m.women, t("women"))}${kpiIf(m.photo_estimate, t("photo_count"))}${kpiIf(m.quorum, t("quorum"))}</div>
    ${live ? `<details class="mt" open><summary><b>${t("assisted_desk")}</b></summary><form id="dk" class="mt"><div class="g3"><div><label for="d_n">${t("name_aadhaar")}</label><input id="d_n" maxlength="80"></div><div><label for="d_l">${t("voter_last4")}</label><input id="d_l" inputmode="numeric" maxlength="4"></div><div><label for="d_w">${t("ward")}</label><input id="d_w" maxlength="20" value="${esc(m.ward || "")}"${m.ward ? " readonly" : ""}></div></div><div class="g2"><div><label for="d_m">${t("phone_number")}</label><input id="d_m" inputmode="numeric" maxlength="10"></div><div><label for="d_g">${t("gender")}</label><select id="d_g"><option value="">${t("choose")}</option><option value="female">${t("g_female")}</option><option value="male">${t("g_male")}</option><option value="other">${t("g_other")}</option></select></div></div><button class="btn p mt">${t("record_attendance")}</button><div class="msg" id="dkm"></div></form></details>` : ""}
    ${started ? `<details class="mt" open><summary><b>${t("photos_auto")}</b></summary><p class="hint">${t("photos_auto_hint")}</p><form id="ph"><input id="p_f" type="file" accept="image/jpeg,image/png" capture="environment"><button class="btn p mt">${t("upload_count")}</button><div class="msg" id="phm"></div></form><canvas id="pc" class="pcanvas" hidden></canvas>
      <div class="thumbs" id="dkth">${m.photos.map(p => `<figure><img data-pid="${p.id}" data-thumb="1" alt=""><figcaption>${photoCap(p)}<br>${p.flags.length ? p.flags.map(f => pill("w", tv(f))).join(" ") : pill("ok", t("checks_passed"))}${photoActs(p)}</figcaption></figure>`).join("")}</div></details>
     <details class="mt" open><summary><b>${t("rec_title")}</b></summary><p class="hint">${t("rec_hint")}</p><form id="rcf"><div class="g2"><div><label for="rc_a">${t("attended_count")}</label><input id="rc_a" inputmode="numeric" value="${m.attended_count ?? ""}"></div><div><label for="rc_o">${t("officials_count")}</label><input id="rc_o" inputmode="numeric" value="${m.officials_count ?? ""}"></div></div><label for="rc_n">${t("officials_present")}</label><input id="rc_n" maxlength="600" value="${esc(m.officials_present || "")}"><button class="btn p mt">${t("save")}</button><div class="msg" id="rcm"></div></form></details>
     <details class="mt" open><summary><b>${t("sheet_title")}</b></summary><p class="hint">${t("sheet_hint")}</p><form id="shf"><label for="sh_f">${t("sheet_file")}</label><input id="sh_f" type="file" accept="image/jpeg,image/png,application/pdf" multiple><label for="sh_n">${t("sheet_note")}</label><input id="sh_n" maxlength="200" placeholder="${esc(t("sheet_note_ph"))}"><button class="btn p mt">${t("upload")}</button><div class="msg" id="shm"></div></form>
      <div class="thumbs" id="shth">${(m.sheets || []).map(x => `<figure>${x.mime === "application/pdf" ? `<a class="btn o sm" href="/api/sheets/${x.id}">📄 ${esc(x.name)}</a>` : `<img data-sid="${x.id}" alt="${esc(t("sheet_title"))}">`}<figcaption><small>🕒 ${esc(fDT(x.uploaded_at))}${x.by_name ? " · " + esc(x.by_name) : ""}</small>${x.note ? `<br><small>${ut(x.note)}</small>` : ""}<div class="mini"><button class="rowbtn shd" type="button" data-id="${x.id}">${t("remove")}</button></div></figcaption></figure>`).join("")}</div></details>
     <details class="mt" open><summary><b>${t("mom_upload")}</b></summary><form id="mo" class="mt"><label for="mo_f">${t("mom_file")}</label><input id="mo_f" type="file" accept=".pdf,.doc,.docx"><label for="mo_t">${t("mom_paste")}</label><textarea id="mo_t" rows="6">${esc(m.mom_text || "")}</textarea>${m.mom_name ? `<p class="hint">${t("current_file")}: <a href="/api/meetings/${m.id}/mom/file">${esc(m.mom_name)}</a></p>` : ""}<button class="btn p">${t("save")}</button><div class="msg" id="mom"></div></form></details>` : ""}
    <div class="card soft mt" id="sgm2"></div>`;
  if (live) { const tick = async () => { try { const c = await api(`/api/meetings/${id}/code`); $("#code").textContent = c.code.slice(0, 3) + " " + c.code.slice(3); let left = c.expires_in; const upd = () => { $("#cleft").textContent = t("changes_in", { t: Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0") }); $("#cbar").style.width = (100 * left / 900) + "%"; }; upd(); clearInterval(codeT); codeT = setInterval(() => { if (!document.body.contains($("#code"))) { clearInterval(codeT); return; } left--; if (left <= 0) { clearInterval(codeT); tick(); } else upd(); }, 1000); } catch (e) { $("#cleft").textContent = e.message; } }; tick();
    $("#dk").addEventListener("submit", e => { e.preventDefault(); const mm = $("#dkm"), b = { name: $("#d_n").value.trim(), voter_last4: $("#d_l").value.trim(), ward: $("#d_w").value.trim(), mobile: $("#d_m").value.trim(), gender: $("#d_g").value };
      if (b.name.length < 2) return say(mm, false, t("v_name")); if (!/^\d{4}$/.test(b.voter_last4)) return say(mm, false, t("v_last4")); if (!b.ward) return say(mm, false, t("v_ward")); if (!MOB.test(b.mobile)) return say(mm, false, t("v_mobile")); if (!b.gender) return say(mm, false, t("v_gender"));
      busy(e.target, async () => { try { const r = await api(`/api/meetings/${id}/desk`, { method: "POST", body: b }); say(mm, true, t("recorded") + " " + esc(r.receipt)); e.target.reset(); } catch (err) { say(mm, false, esc(err.message)); } }); }); }
  loadPhotos(box); const dkth = $("#dkth", box); if (dkth) bindPhotos(dkth, () => liveBox(box, id, alive));
  const ph = $("#ph"); if (ph) ph.addEventListener("submit", e => { e.preventDefault(); const f = $("#p_f").files[0], mm = $("#phm"); if (!f) return say(mm, false, t("v_file"));
    busy(e.target, async () => { try { say(mm, true, t("counting")); const [small, pos] = await Promise.all([shrink(f), getPos2()]); const fd = new FormData(); fd.append("file", small, "photo.jpg"); if (f.lastModified) fd.append("taken_hint", String(f.lastModified / 1000));
      if (pos) { fd.append("lat", String(pos.lat)); fd.append("lng", String(pos.lng)); fd.append("accuracy", String(pos.acc)); }
      const r = await api(`/api/meetings/${id}/photos`, { method: "POST", form: fd }); say(mm, !r.flags.length, `<b>${t("headcount")}: ${r.person_count}</b> · ${esc(r.model)}<br>${photoCap(r)}${r.flags.length ? "<br>" + r.flags.map(x => esc(tv(x))).join(", ") : ""}`); drawBoxes(f, r);
      setTimeout(() => { if (alive() && document.body.contains(box)) liveBox(box, id, alive); }, 6000); } catch (err) { say(mm, false, esc(err.message)); } }); });
  const rcf = $("#rcf"); if (rcf) rcf.addEventListener("submit", e => { e.preventDefault(); const n = x => { const v = $(x).value.trim(); return v === "" ? null : parseInt(v, 10); };
    busy(e.target, async () => { try { await api(`/api/meetings/${id}/record`, { method: "PATCH", body: { attended_count: n("#rc_a"), officials_count: n("#rc_o"), officials_present: $("#rc_n").value.trim() } }); say($("#rcm"), true, t("saved")); } catch (err) { say($("#rcm"), false, esc(err.message)); } }); });
  const shth = $("#shth", box);
  if (shth) { $$("img[data-sid]", shth).forEach(async img => { try { const r = await fetch("/api/sheets/" + img.dataset.sid, { credentials: "same-origin" }); if (r.ok) img.src = URL.createObjectURL(await r.blob()); } catch (e) {} });
    shth.addEventListener("click", async e => { const im = e.target.closest("img[data-sid]"), d = e.target.closest(".shd");
      if (im && im.src) { openDlg(t("sheet_title"), `<img class="gimg" alt="" src="${im.src}">`, true); return; }
      if (d) { if (!confirm(t("confirm_remove"))) return; try { await api("/api/sheets/" + d.dataset.id, { method: "DELETE" }); toast(t("saved")); liveBox(box, id, alive); } catch (err) { toast(err.message, true); } } }); }
  const shf = $("#shf"); if (shf) shf.addEventListener("submit", e => { e.preventDefault(); const fs = [...$("#sh_f").files], mm = $("#shm"); if (!fs.length) return say(mm, false, t("v_file"));
    busy(e.target, async () => { try { for (const f of fs) { const fd = new FormData(), small = f.type.startsWith("image/") ? await shrink(f) : f; fd.append("file", small, small === f ? f.name : "attendance-sheet.jpg"); fd.append("note", $("#sh_n").value.trim()); await api(`/api/meetings/${id}/sheets`, { method: "POST", form: fd }); }
      say(mm, true, t("sheet_saved", { n: fs.length })); setTimeout(() => { if (alive() && document.body.contains(box)) liveBox(box, id, alive); }, 900); } catch (err) { say(mm, false, esc(err.message)); } }); });
  const mo = $("#mo"); if (mo) mo.addEventListener("submit", e => { e.preventDefault(); const fd = new FormData(), f = $("#mo_f").files[0], tx = $("#mo_t").value.trim(); if (!f && !tx) return say($("#mom"), false, t("v_mom")); if (f) fd.append("file", f); fd.append("text", tx);
    busy(e.target, async () => { try { await api(`/api/meetings/${id}/mom`, { method: "POST", form: fd }); say($("#mom"), true, t("saved")); } catch (err) { say($("#mom"), false, esc(err.message)); } }); });
  if (m.status === "upcoming") { suggestionsBox($("#sgm2"), m); const ms = (m.starts_at - Date.now() / 1000) * 1000;
    if (ms > 0 && ms < 2 ** 31 - 1) setTimeout(() => { if (alive() && document.body.contains(box)) liveBox(box, id, alive); }, ms + 1500); }
  else $("#sgm2").remove();
}
async function shrink(file) { if (file.size <= 3.5 * 1024 * 1024) return file; try { const bmp = await createImageBitmap(file, { imageOrientation: "from-image" }); const k = Math.min(1, 2400 / Math.max(bmp.width, bmp.height)), cv = document.createElement("canvas"); cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k); cv.getContext("2d").drawImage(bmp, 0, 0, cv.width, cv.height); return await new Promise(res => cv.toBlob(b => res(b || file), "image/jpeg", 0.88)); } catch (e) { return file; } }
async function drawBoxes(file, r) { try { const bmp = await createImageBitmap(file, { imageOrientation: "from-image" }), cv = $("#pc"); const k = Math.min(1, 1200 / Math.max(bmp.width, bmp.height)); cv.width = bmp.width * k; cv.height = bmp.height * k; const g = cv.getContext("2d"); g.drawImage(bmp, 0, 0, cv.width, cv.height); const sx = cv.width / r.width, sy = cv.height / r.height; g.lineWidth = 2; g.strokeStyle = "#22c55e"; r.boxes.forEach(b => g.strokeRect(b[0] * sx, b[1] * sy, (b[2] - b[0]) * sx, (b[3] - b[1]) * sy)); const ln = [t("headcount") + ": " + r.person_count, fDT(r.taken_at || r.uploaded_at || Date.now() / 1000), r.lat != null ? Number(r.lat).toFixed(5) + ", " + Number(r.lng).toFixed(5) : t("ph_loc_none")];
  g.fillStyle = "rgba(0,0,0,.65)"; g.fillRect(8, 8, 300, 74); g.fillStyle = "#fff"; g.font = "bold 18px sans-serif"; g.fillText(ln[0], 16, 31); g.font = "14px sans-serif"; g.fillText(ln[1], 16, 52); g.fillText(ln[2], 16, 72); cv.hidden = false; } catch (e) {} }

// ------------------------------------------------------------------ administration
let ADMTAB = store.get("sp_admtab", "meet"), ADMGP = store.get("sp_admgp", null);
async function adminOverview(alive) {
  const box = $("#aovb"); if (!box) return;
  let d; try { d = await api("/api/admin/overview" + (ADMGP && ADMGP.id ? "?gp_id=" + ADMGP.id : "")); } catch (e) { box.innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; return; }
  if (!alive()) return;
  const T = d.totals, gpc = x => `<td>${esc(x.gp || "")}</td>`;
  const tbl = (head, rows, n) => `<div class="scroll" style="max-height:480px;overflow-y:auto"><table class="stack"><thead><tr><th>${t("village_panchayat")}</th>${head.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows || `<tr><td colspan="${n + 1}">${empty(t("nothing_yet"))}</td></tr>`}</tbody></table></div>`;
  const tabs = {
    meet: () => tbl([t("date"), t("meeting"), t("ward"), t("checkins"), t("women"), t("quorum")], d.meetings.map(m => `<tr>${gpc(m)}<td class="nw">${esc(fDT(m.starts_at))}</td><td>${esc(mT(m))}</td><td>${esc(m.ward || "")}</td><td class="n">${m.checkins}</td><td class="n">${m.women}</td><td>${m.quorum ? (m.checkins >= m.quorum ? pill("ok", t("met")) : pill("b", t("not_met"))) : ""}</td></tr>`).join(""), 6),
    att: () => tbl([t("time"), t("name"), t("meeting"), t("ward"), t("voter_id"), t("phone_number"), t("status")], d.checkins.map(c => `<tr>${gpc(c)}<td class="nw">${esc(fDT(c.created_at))}</td><td><b>${esc(c.name)}</b><br><small>${t("g_" + c.gender)}</small></td><td>${esc(c.meeting)}</td><td>${esc(c.ward || "")}</td><td>${esc(c.id_masked)}${c.roll_match ? " " + pill("ok", t("on_voter_list")) : ""}</td><td>${tel(c.mobile)}</td><td>${pill(c.verify_status === "verified" ? "ok" : c.verify_status === "pending" ? "w" : "b", t("vs_" + c.verify_status))}</td></tr>`).join(""), 7),
    grv: () => tbl([t("ref"), t("grievance"), t("citizen"), t("status"), t("progress")], d.grievances.map(g => `<tr class="click agr" data-ref="${esc(g.ref)}">${gpc(g)}<td><b>${esc(g.ref)}</b><br><small class="muted">${esc(fDate(g.created_at))}</small></td><td><b>${ut(g.subject)}</b> ${g.private ? "🔒" : ""}<br><small>${esc(catTxt(g))}</small></td><td>${esc(g.owner)}</td><td>${pill(gstCls(g.status), t("gs_" + g.status))}</td><td style="min-width:90px">${bar(g.progress, "var(--ok)")}<small>${g.progress}%</small></td></tr>`).join(""), 5),
    res: () => tbl([t("date"), t("number"), t("subject"), t("decision"), t("status")], d.resolutions.map(r => `<tr>${gpc(r)}<td class="nw">${esc(fDate(r.starts_at))}</td><td>${esc(r.number)}</td><td><b>${ut(r.subject)}</b><br><small class="muted">${esc(r.meeting)} · v${r.version}</small>${r.doc_name ? `<br><a href="/api/resolutions/${r.id}/document">${ic("doc")}${esc(r.doc_name)}</a>` : ""}</td><td>${esc(tv(r.decision))}</td><td>${esc(tv(r.impl_status))}</td></tr>`).join(""), 5),
    bud: () => tbl([t("year"), t("receipts"), t("expenditure"), t("lines")], d.budget.map(b => `<tr>${gpc(b)}<td>${esc(b.year)}</td><td class="n">${rupees(b.receipts)}</td><td class="n">${rupees(b.expenditure)}</td><td class="n">${b.lines}</td></tr>`).join(""), 4)
      + (d.funds.length ? `<h4 class="mt">${t("scheme_funds")}</h4>` + tbl([t("year"), t("scheme"), t("received"), t("spent"), t("balance")], d.funds.map(f => `<tr>${gpc(f)}<td>${esc(f.year)}</td><td>${esc(f.scheme)}</td><td class="n">${rupees(f.received)}</td><td class="n">${rupees(f.spent)}</td><td class="n">${rupees(f.opening + f.received - f.spent)}</td></tr>`).join(""), 5) : ""),
    docs: () => tbl([t("category"), t("title"), t("year"), t("uploaded")], d.documents.map(x => `<tr>${gpc(x)}<td>${esc(x.category)}</td><td><a href="/api/documents/${x.id}">${ic("doc")}${ut(x.title)}</a></td><td>${esc(x.year || "")}</td><td class="nw">${esc(fDate(x.uploaded_at))}</td></tr>`).join(""), 4),
    works: () => tbl([t("work_name"), t("scheme"), t("status"), t("progress"), t("spent")], d.works.map(w => `<tr>${gpc(w)}<td><b>${ut(w.name)}</b></td><td>${esc(w.scheme || "")}</td><td>${t("ws_" + w.status)}</td><td style="min-width:90px">${bar(w.progress, "var(--gr)")}<small>${w.progress}%</small></td><td class="n">${rupees(w.spent)} / ${rupees(w.sanctioned)}</td></tr>`).join(""), 5),
  };
  tabs.nts = () => tbl([t("date"), t("nt_subject"), t("by"), t("nt_emailed_col")], d.notices.map(x => `<tr>${gpc(x)}<td class="nw">${esc(fDT(x.created_at))}${x.event_at ? `<br><small>📅 ${esc(fDT(x.event_at))}</small>` : ""}</td><td><b>${ut(x.title)}</b>${x.body ? `<br><small>${ut(x.body.slice(0, 200))}</small>` : ""}</td><td>${esc(x.by_name || "")}</td><td class="n">${x.emailed}</td></tr>`).join(""), 4);
  tabs.sapp = () => tbl([t("date"), t("n_schemes"), t("citizen"), t("status")], d.scheme_apps.map(x => `<tr>${gpc(x)}<td class="nw">${esc(fDT(x.created_at))}</td><td><b>${esc(x.scheme)}</b>${x.note ? `<br><small>${ut(x.note)}</small>` : ""}</td><td>${esc(x.citizen)}</td><td>${sasPill(x.status)}${x.reply ? `<br><small>${esc(x.reply)}</small>` : ""}</td></tr>`).join(""), 4);
  tabs.camps = () => tbl([t("date"), t("title"), t("venue"), t("status")], d.camps.map(x => `<tr>${gpc(x)}<td class="nw">${esc(fDT(x.starts_at))}</td><td><b>${ut(x.title)}</b><br><small>${esc(tv(x.camp_type))}</small></td><td>${esc(x.venue)}</td><td>${x.cancelled ? pill("b", t("cancelled")) : x.starts_at > Date.now() / 1000 ? pill("w", t("upcoming")) : pill("ok", t("held"))}</td></tr>`).join(""), 4);
  const names = { meet: t("n_meetings"), att: t("att_checkins"), grv: t("n_grievance"), res: t("tab_res"), bud: t("tab_bud"), docs: t("tab_docs"), works: t("n_works"), nts: t("notices"), sapp: t("sch_requests"), camps: t("n_health") };
  // Only tabs and counts that have something in them.
  const has = { meet: d.meetings.length, att: d.checkins.length, grv: d.grievances.length, res: d.resolutions.length, bud: d.budget.length + d.funds.length, docs: d.documents.length, works: d.works.length, nts: d.notices.length, sapp: d.scheme_apps.length, camps: d.camps.length };
  const keys = Object.keys(tabs).filter(k => has[k]);
  if (!keys.includes(ADMTAB)) ADMTAB = keys[0];
  box.innerHTML = `${d.scope ? `<p><b>${esc(d.scope.name)}</b> · ${esc(d.scope.block)}, ${esc(d.scope.district)}</p>` : ""}
    ${kpiRow("", kpiIf(T.meetings_held, t("meetings_held")), kpiIf(T.checkins, t("checkins")), T.checkins ? kpi(Math.round(100 * T.women / T.checkins) + "%", t("women_share")) : "", kpiIf(T.grievances_open, t("open_grievances_gp")), kpiIf(T.grievances_resolved, t("gs_Resolved")), kpiIf(T.resolutions, t("tab_res")), kpiIf(T.documents, t("tab_docs")), kpiIf(T.works, t("n_works")), kpiIf(T.citizens, t("role_citizen")), kpiIf(T.notices, t("notices")), kpiIf(T.scheme_requests, t("sch_requests")))}
    ${keys.length ? "" : empty(t("nothing_yet"))}<div class="tabs inline adm-tabs"${keys.length ? "" : " hidden"}>${keys.map(k => `<button data-at="${k}" aria-selected="${ADMTAB === k}">${esc(names[k])}</button>`).join("")}</div><div class="mt">${ADMTAB ? tabs[ADMTAB]() : ""}</div>`;
  $$("[data-at]", box).forEach(b => b.addEventListener("click", () => { ADMTAB = b.dataset.at; store.set("sp_admtab", ADMTAB); adminOverview(alive); }));
  box.onclick = e => { const r = e.target.closest(".agr"); if (r) { SELGRV = r.dataset.ref; store.set("sp_selgrv", SELGRV); go("grievance"); } };
}
async function pgAdmin(v, alive) {
  const q = store.get("sp_aq", { q: "", role: "" }), aq = store.get("sp_auq", "");
  const [u, a, hl] = await Promise.all([api(`/api/admin/users?q=${encodeURIComponent(q.q)}&role=${q.role}`), api("/api/admin/audit?q=" + encodeURIComponent(aq)),
    api("/api/health").catch(() => ({})), authCfg()]); if (!alive()) return;
  const cfg = AUTHCFG || {};
  const DES = ["Special Officer", "Village Panchayat President", "Vice President", "Panchayat Secretary", "Block Development Officer", "Ward Member", "Other"];
  const desOpts = sel => DES.concat(sel && !DES.includes(sel) ? [sel] : []).map(x => `<option value="${esc(x)}"${x === sel ? " selected" : ""}>${esc(tv(x))}</option>`).join("");
  const st = (ok, yes, no) => `<li><span>${ok ? "✅" : "⚠️"} ${esc(ok ? yes : no)}</span></li>`;
  v.innerHTML = page(t("n_admin"), t("admin_sub2"), `
    <div class="g2"><div class="card"><h3>${t("my_working_gp")}</h3><p><b>${ME.gp ? esc(ME.gp.name + ", " + ME.gp.block + ", " + ME.gp.district) : t("no_gp")}</b></p><p class="hint">${t("working_gp_hint")}</p><div id="wpk"></div></div>
     <div class="card"><h3>${t("adm_status")}</h3><ul class="facts">${st(hl.ok, t("adm_st_db_ok", { d: hl.database || "" }), (hl.problem || t("adm_st_db_bad")))}${st(hl.headcount_model, t("adm_st_ai_ok"), t("adm_st_ai_bad"))}${st(cfg.email, t("adm_st_mail_ok"), t("adm_st_mail_bad"))}${st(cfg.sms, t("adm_st_sms_ok"), t("adm_st_sms_bad"))}${st(hl.admin_password_set, t("adm_st_pw_ok"), t("adm_st_pw_bad"))}</ul>
       ${hl.locations ? `<p class="hint">${t("adm_st_loc", { d: num(hl.locations.districts, 0), b: num(hl.locations.blocks, 0), g: num(hl.locations.gram_panchayats, 0) })}</p>` : ""}
       ${cfg.email ? `<p class="hint">${t("mail_from_is", { f: esc(cfg.email_from || "") })}</p>${cfg.email_warning === "test_sender" ? `<p class="msg show w">${t("mail_test_sender")}</p>` : ""}
         <form id="mtf" class="row mt" novalidate><input id="mt_to" type="email" maxlength="254" placeholder="${esc(t("email"))}" value="${esc(ME.email || "")}" aria-label="${esc(t("email"))}"><button class="btn o sm">${t("mail_test_btn")}</button></form><div class="msg" id="mtm" role="alert"></div>`
         : `<p class="hint">${t("mail_setup_steps")}</p>`}
       ${cfg.email ? `<p class="hint">${t("sent_via", { p: esc([cfg.email_provider].concat(cfg.email_fallbacks || []).join(" → ")) })}</p>` : ""}
       ${cfg.sms ? `<p class="hint">${t("sms_via", { p: esc([cfg.sms_provider].concat(cfg.sms_fallbacks || []).join(" → ")) })}</p><form id="stf" class="row mt" novalidate><input id="st_to" inputmode="numeric" maxlength="10" placeholder="${esc(t("mobile"))}" value="${esc(ME.mobile || "")}" aria-label="${esc(t("mobile"))}"><button class="btn o sm">${t("sms_test_btn")}</button></form><div class="msg" id="stm" role="alert"></div>` : ""}
       <details class="mt" id="mchk"><summary><b>${t("msg_check")}</b></summary><p class="hint">${t("msg_check_hint")}</p><ul class="facts" id="mchkl"></ul></details></div></div>
    ${allBoxes()}
    <form class="card mt" id="of"><h3>${t("create_official")}</h3><p class="hint">${t("create_official_hint")}</p><div class="g2"><div><label for="o_n">${t("full_name")}</label><input id="o_n" maxlength="80"></div><div><label for="o_m">${t("mobile")}</label><input id="o_m" inputmode="numeric" maxlength="10"></div></div>
      <div class="g3"><div><label for="o_e">${t("email_optional")}</label><input id="o_e" type="email" maxlength="254"></div><div><label for="o_d">${t("designation")}</label><select id="o_d">${desOpts("")}</select></div><div><label for="o_r">${t("role")}</label><select id="o_r"><option value="official">${t("role_official")}</option><option value="admin">${t("role_admin")}</option></select></div></div>
      <h4 class="mt">${t("village_panchayat")}</h4><div id="opk"></div><label for="o_p">${t("temp_password")}</label><div class="mini"><input id="o_p" maxlength="64" style="flex:1 1 220px"><button class="btn o sm" type="button" id="o_g">${t("adm_gen_pw")}</button></div><div class="hint">${t("temp_pw_hint")}</div><button class="btn p mt">${t("create")}</button><div class="msg" id="om"></div></form>
    <div class="card mt" id="aov"><h3>${t("adm_overview")}</h3><p class="hint">${t("adm_overview_sub")}</p><div class="mini mb"><label class="check"><input type="checkbox" id="aov_all"${ADMGP ? "" : " checked"}> ${t("all_gps")}</label></div><div id="aovpk"${ADMGP ? "" : " hidden"}></div><div id="aovb" class="mt">${t("loading")}</div></div>
    <div class="card mt"><h3>${t("users")} <small class="muted">(${u.users.length})</small></h3><div class="mini mb"><input id="uq" value="${esc(q.q)}" placeholder="${esc(t("search_users2"))}" aria-label="${esc(t("search_users2"))}"><select id="ur" aria-label="${t("role")}"><option value="">${t("all_roles")}</option>${["citizen", "official", "admin"].map(r => `<option value="${r}"${r === q.role ? " selected" : ""}>${t("role_" + r)}</option>`).join("")}</select><button class="btn o sm" id="ugo" type="button">${t("search")}</button><a class="btn o sm" href="/api/admin/users.csv?q=${encodeURIComponent(q.q)}&role=${q.role}" download>${ic("doc")}${t("download_csv")}</a></div>
      <div class="scroll" style="max-height:560px;overflow-y:auto"><table class="stack"><thead><tr><th>${t("name")}</th><th>${t("contact")}</th><th>${t("village_panchayat")}</th><th>${t("role")}</th><th>${t("account")}</th></tr></thead><tbody>${u.users.map(x => `<tr><td><b>${esc(x.name)}</b>${x.designation ? `<br><small class="muted">${esc(tv(x.designation))}</small>` : ""}<br><small class="muted">${t("joined")} ${esc(fDate(x.created_at))}${x.last_login ? " · " + t("last_login") + " " + esc(fDate(x.last_login)) : ""}</small></td><td>${esc(x.mobile)}${x.email ? `<br><small>${esc(x.email)}</small>` : ""}</td><td>${x.gp ? esc(x.gp) + `<br><small class="muted">${esc(x.block)}, ${esc(x.district)}</small>` : ""}${x.ward ? `<br><small>${t("ward")} ${esc(x.ward)}</small>` : ""}</td>
        <td>${x.id === ME.id ? t("role_" + x.role) : `<select class="ar" data-id="${x.id}" aria-label="${t("role")}">${["citizen", "official", "admin"].map(r => `<option value="${r}"${r === x.role ? " selected" : ""}>${t("role_" + r)}</option>`).join("")}</select>`}</td>
        <td class="nw">${x.id === ME.id ? pill("ok", t("you")) : `<button class="btn o sm ae" data-id="${x.id}" type="button">${t("edit")}</button> <button class="btn o sm aa" data-id="${x.id}" data-on="${x.active ? 0 : 1}" type="button">${x.active ? t("disable") : t("enable")}</button><br><button class="rowbtn ap" data-id="${x.id}" type="button">${t("reset_password")}</button> <button class="rowbtn ad" data-id="${x.id}" type="button">${t("delete")}</button>`}${x.locked_until > Date.now() / 1000 ? " " + pill("b", t("locked")) : ""}${x.active ? "" : " " + pill("b", t("disabled"))}</td></tr>`).join("") || `<tr><td colspan="5">${empty(t("nothing_yet"))}</td></tr>`}</tbody></table></div></div>
    <div class="card mt"><h3>${t("audit_log")}</h3><div class="mini mb"><input id="auq" value="${esc(aq)}" placeholder="${esc(t("search_audit"))}" aria-label="${esc(t("search_audit"))}"><button class="btn o sm" id="aug" type="button">${t("search")}</button><a class="btn o sm" href="/api/admin/audit.csv?q=${encodeURIComponent(aq)}" download>${ic("doc")}${t("download_csv")}</a></div><div class="scroll" style="max-height:440px;overflow-y:auto"><table><thead><tr><th>${t("time")}</th><th>${t("user")}</th><th>${t("action")}</th><th>${t("detail")}</th><th>${t("village_panchayat")}</th><th>IP</th></tr></thead><tbody>${a.audit.map(x => `<tr><td class="nw">${esc(fDT(x.at))}</td><td>${esc(x.name || "")}</td><td>${esc(x.action.replace(/_/g, " "))}</td><td>${esc(x.detail)}</td><td>${esc(x.gp || "")}</td><td>${esc(x.ip)}</td></tr>`).join("") || `<tr><td colspan="6">${empty(t("nothing_yet"))}</td></tr>`}</tbody></table></div></div>`);
  const opk = picker($("#opk"), () => {}, ME.gp ? { id: ME.gp.id, block_id: ME.gp.block_id, district_id: ME.gp.district_id } : null);
  adminOverview(alive);
  picker($("#aovpk"), id => { ADMGP = { id }; store.set("sp_admgp", ADMGP); adminOverview(alive); }, null);
  $("#aov_all").addEventListener("change", e => { $("#aovpk").hidden = e.target.checked; if (e.target.checked) { ADMGP = null; store.set("sp_admgp", null); adminOverview(alive); } });
  picker($("#wpk"), setWorkingGp, ME.gp ? { id: ME.gp.id, block_id: ME.gp.block_id, district_id: ME.gp.district_id } : null);
  const genPw = () => "Sabha" + Math.random().toString(36).slice(2, 6) + (Math.floor(Math.random() * 90) + 10) + "#";
  $("#o_g").addEventListener("click", () => { $("#o_p").value = genPw(); });
  const mtf = $("#mtf"); if (mtf) mtf.addEventListener("submit", e => { e.preventDefault(); const to = $("#mt_to").value.trim(); if (!EMAIL.test(to)) return say($("#mtm"), false, t("v_email"));
    busy(e.target, async () => { try { const r = await api("/api/admin/mail-test", { method: "POST", body: { to } }); say($("#mtm"), true, esc(t("mail_test_ok", { e: to }))); } catch (err) { say($("#mtm"), false, esc(err.message)); } }); });
  api("/api/admin/messaging-check").then(r => { if (!alive()) return; const l = $("#mchkl"); if (!l) return;
    l.innerHTML = r.vars.map(x => `<li><span>${x.ok ? "✅" : x.optional ? "➖" : "⚠️"} <code>${esc(x.name)}</code> ${x.ok ? t("msg_var_ok") : x.optional ? t("msg_var_optional") : t("msg_var_missing")}</span></li>`).join("")
      + (r.email_warning === "test_sender" ? `<li><span>⚠️ ${t("mail_test_sender")}</span></li>` : "")
      + (r.email_warning === "public_sender" ? `<li><span>⚠️ ${t("mail_public_sender")}</span></li>` : "");
    if (r.vars.some(x => !x.ok && !x.optional)) $("#mchk").open = true; }).catch(() => {});
  const stf = $("#stf"); if (stf) stf.addEventListener("submit", e => { e.preventDefault(); const to = $("#st_to").value.trim(); if (!MOB.test(to)) return say($("#stm"), false, t("v_mobile"));
    busy(e.target, async () => { try { const r = await api("/api/admin/sms-test", { method: "POST", body: { to } }); say($("#stm"), true, esc(t("sms_test_ok", { m: to, p: r.provider || "" })) + (r.status ? " (" + esc(r.status) + ")" : "") + (r.fallback_reason ? "<br>" + esc(r.fallback_reason) : "")); } catch (err) { say($("#stm"), false, esc(err.message)); } }); });
  $("#of").addEventListener("submit", e => { e.preventDefault(); const b = { name: $("#o_n").value.trim(), mobile: $("#o_m").value.trim(), email: $("#o_e").value.trim(), designation: $("#o_d").value, role: $("#o_r").value, gp_id: opk.get(), password: $("#o_p").value };
    if (b.name.length < 2) return say($("#om"), false, t("v_name")); if (!MOB.test(b.mobile)) return say($("#om"), false, t("v_mobile")); if (b.role === "official" && !b.gp_id) return say($("#om"), false, t("v_village")); if (!b.password) return say($("#om"), false, t("adm_need_pw"));
    busy(e.target, async () => { try { await api("/api/admin/officials", { method: "POST", body: b });
      openDlg(t("adm_created"), `<p>${t("adm_created_hint")}</p><dl class="kv"><dt>${t("name")}</dt><dd>${esc(b.name)}</dd><dt>${t("mobile")}</dt><dd class="mono">${esc(b.mobile)}</dd><dt>${t("temp_password")}</dt><dd class="mono big2">${esc(b.password)}</dd><dt>${t("portal")}</dt><dd>${t(b.role === "admin" ? "portal_admin" : "portal_official")}</dd></dl>`);
      dlg.addEventListener("close", () => render(), { once: true }); } catch (err) { say($("#om"), false, esc(err.message)); } }); });
  $("#ugo").addEventListener("click", () => { store.set("sp_aq", { q: $("#uq").value.trim(), role: $("#ur").value }); render(); });
  $("#uq").addEventListener("keydown", e => { if (e.key === "Enter") $("#ugo").click(); });
  $("#aug").addEventListener("click", () => { store.set("sp_auq", $("#auq").value.trim()); render(); });
  $("#auq").addEventListener("keydown", e => { if (e.key === "Enter") $("#aug").click(); });
  v.addEventListener("change", async e => { const s = e.target.closest(".ar"); if (!s) return; try { await api("/api/admin/users/" + s.dataset.id, { method: "PATCH", body: { role: s.value } }); toast(t("saved")); } catch (err) { toast(err.message, true); render(); } });
  v.addEventListener("click", async e => { const b = e.target.closest(".aa"), p = e.target.closest(".ap"), ed = e.target.closest(".ae"), del = e.target.closest(".ad");
    try { if (b) { await api("/api/admin/users/" + b.dataset.id, { method: "PATCH", body: { active: b.dataset.on === "1" } }); toast(t("saved")); render(); }
      if (p) { if (!confirm(t("adm_reset_q"))) return; const r = await api(`/api/admin/users/${p.dataset.id}/reset-password`, { method: "POST" }); openDlg(t("reset_password"), `<p>${t("temp_pw_given")}</p><p class="big2 mono">${esc(r.temporary_password)}</p><p class="hint">${t("temp_pw_hint")}</p>`); }
      if (del) { const x = u.users.find(y => String(y.id) === del.dataset.id); if (!confirm(t("adm_delete_q", { n: x ? x.name : "" }))) return; await api("/api/admin/users/" + del.dataset.id, { method: "DELETE" }); toast(t("saved")); render(); }
      if (ed) { const x = u.users.find(y => String(y.id) === ed.dataset.id); if (!x) return;
        const box = openDlg(t("adm_edit_user"), `<form id="euf"><div class="g2"><div><label for="eu_n">${t("full_name")}</label><input id="eu_n" maxlength="80" value="${esc(x.name)}"></div><div><label for="eu_m">${t("mobile")}</label><input id="eu_m" inputmode="numeric" maxlength="10" value="${esc(x.mobile)}"></div></div>
          <div class="g2"><div><label for="eu_e">${t("email_optional")}</label><input id="eu_e" type="email" maxlength="254" value="${esc(x.email || "")}"></div><div><label for="eu_w">${t("ward")}</label><input id="eu_w" maxlength="20" value="${esc(x.ward || "")}"></div></div>
          ${x.role !== "citizen" ? `<label for="eu_d">${t("designation")}</label><select id="eu_d">${desOpts(x.designation)}</select>` : ""}
          <h4 class="mt">${t("village_panchayat")}</h4><p class="hint">${x.gp ? esc(x.gp + ", " + x.block + ", " + x.district) : t("no_gp")}</p><div id="eupk"></div>
          <button class="btn p mt">${t("save")}</button><div class="msg" id="eum"></div></form>`, true);
        let newGp = null; picker($("#eupk", box), id => { newGp = id; }, null);
        $("#euf", box).addEventListener("submit", ev => { ev.preventDefault(); const body = { name: $("#eu_n").value.trim(), mobile: $("#eu_m").value.trim(), email: $("#eu_e").value.trim(), ward: $("#eu_w").value.trim() };
          const d = $("#eu_d"); if (d) body.designation = d.value; if (newGp) body.gp_id = newGp;
          if (body.name.length < 2) return say($("#eum"), false, t("v_name")); if (!MOB.test(body.mobile)) return say($("#eum"), false, t("v_mobile"));
          busy(ev.target, async () => { try { await api("/api/admin/users/" + x.id, { method: "PATCH", body }); dlg.close(); toast(t("saved")); render(); } catch (err) { say($("#eum"), false, esc(err.message)); } }); }); }
    } catch (err) { toast(err.message, true); } });
}

// ------------------------------------------------------------------ government schemes (every login): category-wise,
// searchable; each opens a page with what you get, who can apply and an Apply button to the official website.
// Officials and the administrator add, edit, hide and restore schemes; villagers can ask the Panchayat for help applying.
const SCAT = { "Agriculture & farmers": "agri", "Housing, water & sanitation": "house", "Health": "health", "Women & children": "women",
  "Education & scholarships": "edu", "Jobs & skills": "jobs", "Business & self-employment": "biz", "Pensions & social security": "pension",
  "Banking & insurance": "bank", "Food & ration": "food", "Energy & LPG": "energy", "Persons with disabilities": "pwd",
  "Fisheries & animal husbandry": "fish", "SC/ST, backward classes & minorities": "social", "Village development": "village", "Other": "other" };
const SCAT_ICON = { agri: "🌾", house: "🏠", health: "🏥", women: "👩‍👧", edu: "🎓", jobs: "🛠️", biz: "💼", pension: "👴", bank: "🏦", food: "🍚", energy: "⚡", pwd: "♿", fish: "🐟", social: "🤝", village: "🏘️", other: "📌" };
const catName = c => SCAT[c] ? t("scat_" + SCAT[c]) : c;
const catIcon = c => SCAT_ICON[SCAT[c]] || "📌";
const levelName = l => l === "Central" ? t("sch_central") : l === "Tamil Nadu" ? t("sch_tn") : l === "Central + Tamil Nadu" ? t("sch_central_tn") : l === "Panchayat" ? t("sch_local") : l;
const sasKey = st => "sas_" + String(st).toLowerCase().replace(/[^a-z]+/g, "_");
const sasPill = st => pill(st === "Approved" ? "ok" : st === "Rejected" ? "b" : "w", t(sasKey(st)));
// Who a scheme is for (filter chips), status badges, the eligibility checker and the citizen services list.
const SAUD = ["farmer", "women", "student", "youth", "elderly", "disability", "worker", "poor", "sc_st", "business", "children", "fisher"];
const SAUD_ICON = { farmer: "🌾", women: "👩", student: "🎓", youth: "🧑", elderly: "👴", disability: "♿", worker: "🔧", poor: "🏠", sc_st: "🤝", business: "💼", children: "🧒", fisher: "🐟" };
const SOCC = ["farmer", "student", "worker", "self_employed", "salaried", "homemaker", "unemployed", "fisher"];
const stPill = st => st === "open" ? "" : pill(st === "closed" ? "b" : st === "announced" ? "w" : "ok", t("sst_" + st));
const isNew = s => (s.updated_on || "") >= "2025-01";
let SCH = { q: "", cat: "", aud: "", lvl: "", fresh: false, cats: Object.keys(SCAT) };
const ESEVAI = "https://tnesevai.tn.gov.in/";  // Revenue Department certificates are applied for on TN e-Sevai
const SERVICES = [["aadhaar", "🪪", "https://uidai.gov.in/"], ["pan", "💳", "https://www.incometax.gov.in/"], ["voter", "🗳️", "https://voters.eci.gov.in/"],
  ["ration", "🍚", "https://www.tnpds.gov.in/"], ["certs", "📜", ESEVAI], ["community", "📜", ESEVAI], ["income", "📜", ESEVAI],
  ["nativity", "📜", ESEVAI], ["residence", "🏠", ESEVAI], ["firstgrad", "🎓", ESEVAI], ["legalheir", "📜", ESEVAI], ["widow", "📜", ESEVAI],
  ["obc", "📜", ESEVAI], ["marriage", "💍", "https://tnreginet.gov.in/"], ["ec", "🏘️", "https://tnreginet.gov.in/"],
  ["vptax", "🏛️", "https://vptax.tnrd.tn.gov.in/"], ["patta", "🗺️", "https://eservices.tn.gov.in/"],
  ["velai", "💼", "https://tnvelaivaaippu.gov.in/"], ["udid", "♿", "https://www.swavlambancard.gov.in/"], ["eshram", "👷", "https://eshram.gov.in/"],
  ["birth", "👶", "https://crsorgi.gov.in/"], ["dl", "🚗", "https://parivahan.gov.in/"], ["passport", "🛂", "https://www.passportindia.gov.in/"],
  ["digilocker", "📂", "https://www.digilocker.gov.in/"], ["umang", "📱", "https://web.umang.gov.in/"], ["ayushman", "🏥", "https://beneficiary.nha.gov.in/"],
  ["cmhelp", "☎️", "https://cmhelpline.tnega.org/"], ["pgportal", "📮", "https://pgportal.gov.in/"]];
const HELPLINES = [["112", "hl_emergency"], ["108", "hl_ambulance"], ["1098", "hl_child"], ["181", "hl_women"], ["1930", "hl_cyber"], ["14567", "hl_elderly"],
  ["1100", "hl_cm"], ["1947", "hl_aadhaar"], ["18001801551", "hl_kisan"], ["104", "hl_health"]];
function schemeMatch(s, f) {  // true when nothing in the answers rules the scheme out (unanswered questions never rule out)
  const r = s.rules || {}, age = f.age === "" || f.age == null ? null : +f.age;
  if (age != null && r.age_min != null && age < r.age_min) return false;
  if (age != null && r.age_max != null && age > r.age_max) return false;
  if (r.gender && f.gender && f.gender !== r.gender) return false;
  if (r.area && f.area && f.area !== r.area) return false;
  if (r.income_max != null && f.income !== "" && f.income != null && +f.income > r.income_max) return false;
  if (r.tn_only && f.tn === "no") return false;
  if (r.bpl && f.bpl === "no") return false;
  if (r.occupations && r.occupations.length && f.occ && !r.occupations.includes(f.occ)) return false;
  if (r.categories && r.categories.length && f.cat && !r.categories.includes(f.cat)) return false;
  return true;
}
function schemeWhy(s) {  // the conditions that made the match, in plain words
  const r = s.rules || {}, out = [];
  if (r.age_min != null || r.age_max != null) out.push(r.age_max == null ? t("why_age_min", { a: r.age_min }) : r.age_min == null ? t("why_age_max", { b: r.age_max }) : t("why_age", { a: r.age_min, b: r.age_max }));
  if (r.gender === "female") out.push(t("why_women")); if (r.gender === "male") out.push(t("why_men"));
  if (r.area) out.push(t(r.area === "rural" ? "why_rural" : "why_urban"));
  if (r.income_max != null) out.push(t("why_income", { n: rupees(r.income_max) }));
  if (r.bpl) out.push(t("why_bpl")); if (r.tn_only) out.push(t("why_tn"));
  if (r.occupations && r.occupations.length) out.push(r.occupations.map(o => t("occ_" + o)).join(" / "));
  if (r.categories && r.categories.length) out.push(r.categories.map(c => c.toUpperCase()).join(" / "));
  return out;
}
const schemeCard = (s, mine) => `<div class="scheme scard" data-id="${s.id}" tabindex="0" role="link"><span class="sch-lvl">${esc(levelName(s.level))}${s.gp_id ? " · " + esc(s.gp_name || "") : ""}${isNew(s) ? ` <span class="snew">${t("sch_new")}</span>` : ""}</span>
  <b class="sn">${esc(s.name_tr || s.name)}</b>${s.name_tr && s.name_tr !== s.name ? `<small class="muted">${esc(s.name)}</small>` : ""}
  ${s.benefit ? `<span class="sben">✅ ${esc(s.benefit_tr || s.benefit)}</span>` : ""}<p class="ss">${esc(s.summary_tr || s.summary)}</p>
  ${(s.audience || "").split(" ").filter(a => SAUD.includes(a)).length ? `<span class="saud">${s.audience.split(" ").filter(a => SAUD.includes(a)).map(a => `<i>${SAUD_ICON[a]} ${esc(t("aud_" + a))}</i>`).join("")}</span>` : ""}
  <span class="sch-go">${mine && mine[s.id] ? sasPill(mine[s.id]) : stPill(s.status)}<span class="nw">${s.apply_url && s.status !== "automatic" ? `<a class="btn p sm" href="${esc(s.apply_url)}" target="_blank" rel="noopener">${t("sch_apply_short")} ↗</a> ` : ""}<b>${t("sch_open")} →</b></span></span></div>`;
function bindCards(root) {
  root.addEventListener("click", e => { if (e.target.closest("a")) return; const c = e.target.closest(".scard[data-id]"); if (c) location.hash = "schemes?id=" + c.dataset.id; });
  root.addEventListener("keydown", e => { if (e.key !== "Enter") return; const c = e.target.closest(".scard[data-id]"); if (c) location.hash = "schemes?id=" + c.dataset.id; });
}
async function translateSchemes(list, alive, redraw) {  // other languages: names, benefits and summaries a few at a time, kept on the server for everyone
  if (LANG === "en") return; const need = list.filter(s => !s.name_tr || (s.benefit && !s.benefit_tr)).map(s => s.id);
  for (let i = 0; i < need.length; i += 12) { if (!alive()) return; let changed = false;
    try { const r = await api("/api/schemes/translate", { method: "POST", body: { lang: LANG, ids: need.slice(i, i + 12) } });
      r.items.forEach(x => { const s = list.find(y => y.id === x.id); if (s && x.name_tr && (x.name_tr !== s.name || x.summary_tr !== s.summary || (x.benefit_tr && x.benefit_tr !== s.benefit))) { s.name_tr = x.name_tr; s.summary_tr = x.summary_tr; if (x.benefit_tr) s.benefit_tr = x.benefit_tr; changed = true; } }); } catch (e) { break; }
    if (!changed) break; if (alive()) redraw(); }
}
async function pgSchemes(v, alive) {
  const qs = new URLSearchParams(location.hash.split("?")[1] || ""), id = +(qs.get("id") || 0), tab = qs.get("tab") || "";
  if (id) return schemeDetail(v, id, alive);
  const d = await api("/api/schemes?lang=" + LANG); if (!alive()) return;
  SCH.cats = d.categories;
  const off = ME && ME.role !== "citizen";
  const cats = d.categories.filter(c => d.schemes.some(s => s.category === c)).concat([...new Set(d.schemes.map(s => s.category))].filter(c => !d.categories.includes(c)));
  if (SCH.cat && !cats.includes(SCH.cat)) SCH.cat = "";
  const mine = {}; (d.mine || []).forEach(a => { mine[a.scheme_id] = a.status; });
  const tabs = `<div class="ptabs" role="tablist">${[["", "📋 " + t("sch_tab_all")], ["check", "🎯 " + t("sch_tab_check")], ["services", "🪪 " + t("sch_tab_services")]].map(([k, l]) => `<a role="tab" class="tab${tab === k ? " on" : ""}" href="#schemes${k ? "?tab=" + k : ""}" aria-selected="${tab === k}">${l}</a>`).join("")}</div>`;
  const auds = SAUD.filter(a => d.schemes.some(s => (s.audience || "").split(" ").includes(a)));
  if (tab === "services") {
    v.innerHTML = page(t("n_schemes"), t("svc_sub"), tabs + `<div class="sgrid">${SERVICES.map(([k, ic, u]) => `<a class="scheme scard svc" href="${u}" target="_blank" rel="noopener"><b class="sn">${ic} ${esc(t("svc_" + k + "_n"))}</b><p class="ss">${esc(t("svc_" + k + "_d"))}</p><span class="sch-go"><small class="muted brk">${esc(u.replace(/^https:\/\//, "").replace(/\/$/, ""))}</small><b>${t("svc_open")} ↗</b></span></a>`).join("")}</div>
      <h2 class="sch-h">☎️ ${t("helplines")}</h2><div class="hlgrid">${HELPLINES.map(([n, k]) => `<a class="hlc" href="tel:${n}"><b${n.length > 8 ? ' class="long"' : ""}>${n.length > 8 ? n.replace(/^(\d{4})(\d{3})(\d+)$/, "$1-$2-$3") : n}</b><span>${esc(t(k))}</span></a>`).join("")}</div>
      <p class="hint mt">${t("svc_note")}</p>`);
    return;
  }
  if (tab === "check") {
    let F = store.get("sp_elig", {}) || {};
    if (ME && !F.gender && ME.gender && ME.gender !== "other") F.gender = ME.gender;
    const sel = (k, opts) => `<select id="el_${k}"><option value="">${t("el_any")}</option>${opts.map(([v2, l]) => `<option value="${v2}"${String(F[k] ?? "") === String(v2) ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    const incomes = [[50000, t("el_inc_1")], [72000, t("el_inc_2")], [120000, t("el_inc_3")], [180000, t("el_inc_4")], [250000, t("el_inc_5")], [500000, t("el_inc_6")], [800000, t("el_inc_7")], [1500000, t("el_inc_8")]];
    const LBL = { age: k => t("age") + ": " + F.age, gender: () => t("g_" + F.gender), tn: () => t("el_tn") + " " + t(F.tn === "yes" ? "el_yes" : "el_no"),
      area: () => t(F.area === "rural" ? "el_rural" : "el_urban"), income: () => (incomes.find(x => String(x[0]) === String(F.income)) || ["", ""])[1],
      bpl: () => "PHH/AAY: " + t(F.bpl === "yes" ? "el_yes" : "el_no"), occ: () => t("occ_" + F.occ), cat: () => F.cat === "general" ? t("el_general") : F.cat.toUpperCase() };
    v.innerHTML = page(t("n_schemes"), t("el_sub"), tabs + `<form class="card" id="elf"><h3>🎯 ${t("el_title")}</h3><p class="hint">${t("el_hint")}</p>
      <div class="elgrid"><div><label for="el_age">${t("age")}</label><input id="el_age" type="number" min="0" max="120" inputmode="numeric" value="${esc(F.age ?? "")}"></div><div><label for="el_gender">${t("gender")}</label>${sel("gender", [["female", t("g_female")], ["male", t("g_male")], ["other", t("g_other")]])}</div>
      <div><label for="el_tn">${t("el_tn")}</label>${sel("tn", [["yes", t("el_yes")], ["no", t("el_no")]])}</div><div><label for="el_area">${t("el_area")}</label>${sel("area", [["rural", t("el_rural")], ["urban", t("el_urban")]])}</div>
      <div><label for="el_income">${t("el_income")}</label>${sel("income", incomes)}</div><div><label for="el_bpl">${t("el_bpl")}</label>${sel("bpl", [["yes", t("el_yes")], ["no", t("el_no")]])}</div>
      <div><label for="el_occ">${t("el_occ")}</label>${sel("occ", SOCC.map(o => [o, t("occ_" + o)]))}</div><div><label for="el_cat">${t("el_cat")}</label>${sel("cat", [["general", t("el_general")], ["obc", "BC / MBC / OBC"], ["sc", "SC"], ["st", "ST"]])}</div></div>
      <div class="mini mt"><button class="btn p">${t("el_go")}</button><button class="btn o" type="button" id="elr">${t("el_reset")}</button></div><p class="hint mt">${t("el_private")}</p></form>
      <div class="card elsum" id="elsum" hidden></div><div id="elres"></div>`);
    let shown = false;
    const show = (animate) => {
      if (!shown) return;
      const list = d.schemes.filter(s => schemeMatch(s, F));
      $("#elsum").innerHTML = `<div class="elsumrow"><div><b>${t("el_your_answers")}</b><div class="saud">${Object.keys(F).map(k => `<i>${esc(LBL[k] ? LBL[k]() : F[k])}</i>`).join("")}</div></div><button class="btn o sm" type="button" id="eled">✏️ ${t("el_edit")}</button></div>`;
      $("#eled").onclick = () => { $("#elf").hidden = false; $("#elsum").hidden = true; $("#elres").innerHTML = ""; shown = false; $("#elf").scrollIntoView({ behavior: "smooth", block: "start" }); };
      $("#elres").innerHTML = `<div class="elhead"><h3>${t("el_found", { n: list.length, all: d.schemes.length })}</h3><p class="hint">${t("el_disclaimer")}</p></div>` +
        (list.length ? `<div class="sgrid elcards">${list.map((s, i) => schemeCard(s, mine).replace('class="scheme scard"', `class="scheme scard${animate ? " pop" : ""}"${animate ? ` style="animation-delay:${Math.min(i, 24) * 90}ms"` : ""}`)
          .replace('<span class="sch-go">', `<span class="swhy">${schemeWhy(s).map(w => `<i>✓ ${esc(w)}</i>`).join("") || `<i>✓ ${esc(t("why_all"))}</i>`}</span><span class="sch-go">`)).join("")}</div>` : empty(t("el_none")));
    };
    $("#elf").addEventListener("submit", e => { e.preventDefault(); F = {}; ["age", "gender", "tn", "area", "income", "bpl", "occ", "cat"].forEach(k => { const x = $("#el_" + k).value; if (x !== "") F[k] = x; });
      if (!Object.keys(F).length) { toast(t("el_need_one"), true); return; }
      store.set("sp_elig", F); shown = true; $("#elf").hidden = true; $("#elsum").hidden = false; show(true); $("#elsum").scrollIntoView({ behavior: "smooth", block: "start" }); });
    $("#elr").addEventListener("click", () => { store.set("sp_elig", {}); render(); });
    bindCards($("#elres"));
    translateSchemes(d.schemes, alive, () => show(false));
    return;
  }
  v.innerHTML = page(t("n_schemes"), t("sch_sub"), tabs + `
   <div class="card mb"><div class="schbar"><input type="search" id="sq" placeholder="${esc(t("sch_search"))}" aria-label="${esc(t("sch_search"))}" value="${esc(SCH.q)}">
     <select id="sc" aria-label="${esc(t("category"))}"><option value="">${t("sch_all")} (${d.schemes.length})</option>${cats.map(c => `<option value="${esc(c)}"${c === SCH.cat ? " selected" : ""}>${catIcon(c)} ${esc(catName(c))}</option>`).join("")}</select>
     <select id="sl" aria-label="${esc(t("sch_f_level"))}"><option value="">${t("sch_lvl_all")}</option><option value="c"${SCH.lvl === "c" ? " selected" : ""}>${t("sch_central")}</option><option value="t"${SCH.lvl === "t" ? " selected" : ""}>${t("sch_tn")}</option></select></div>
    <p class="hint mt">${t("category")}</p><div class="chips schips" id="scc" role="group" aria-label="${esc(t("category"))}"><button type="button" class="chip${SCH.cat ? "" : " on"}" data-c="">📋 ${t("sch_all")} <small></small></button>${cats.map(c => `<button type="button" class="chip${c === SCH.cat ? " on" : ""}" data-c="${esc(c)}" aria-pressed="${c === SCH.cat}">${catIcon(c)} ${esc(catName(c))} <small></small></button>`).join("")}</div>
    <p class="hint mt">${t("sch_for_who")}</p><div class="chips schips" id="sau"><button type="button" class="chip${SCH.aud ? "" : " on"}" data-a="">${t("sch_everyone")}</button>${auds.map(a => `<button type="button" class="chip${a === SCH.aud ? " on" : ""}" data-a="${a}">${SAUD_ICON[a]} ${esc(t("aud_" + a))}</button>`).join("")}<button type="button" class="chip fresh${SCH.fresh ? " on" : ""}" id="sfr">✨ ${t("sch_new_only")}</button></div>
    <p class="hint mt">${t("sch_verify", { d: `<span class="nwd">${esc(d.checked_on ? fDate(Date.parse(d.checked_on + "T12:00:00+05:30") / 1000) : "")}</span>` })} <a href="#schemes?tab=check">${t("sch_check_link")} →</a></p></div>
   ${off ? `<div class="mini mb"><button class="btn p" id="sadd" type="button">+ ${t("sch_add")}</button><button class="btn o" id="sapps" type="button">${t("sch_requests")}</button>${(d.hidden || []).length ? `<button class="btn o" id="shid" type="button">${t("sch_hidden")} (${d.hidden.length})</button>` : ""}</div>`
     : ME ? `<div class="mini mb"><button class="btn o" id="sapps" type="button">${t("sch_my_requests")}</button></div>` : `<p class="hint mb">${t("sch_login_hint")}</p>`}
   <p class="hint" id="scount"></p><div id="slist"></div><div id="sempty" hidden>${empty(t("sch_none"))}</div>`);
  const draw = () => {
    const q = SCH.q.trim().toLowerCase();
    const hit = s => (!SCH.cat || s.category === SCH.cat) && (!SCH.aud || (s.audience || "").split(" ").includes(SCH.aud))
      && (!SCH.lvl || (SCH.lvl === "c" ? /Central/.test(s.level) : /Tamil Nadu/.test(s.level))) && (!SCH.fresh || isNew(s))
      && (!q || [s.name, s.summary, s.benefit, s.department, s.tags, s.name_tr, s.summary_tr, s.benefit_tr, catName(s.category), s.category, (s.audience || "").split(" ").map(a => t("aud_" + a)).join(" ")].join(" ").toLowerCase().includes(q));
    const list = d.schemes.filter(hit);
    // Counts in the category list follow the other filters (who it is for, level, search), so they match the cards shown.
    const cc = SCH.cat; SCH.cat = ""; const base = d.schemes.filter(hit); SCH.cat = cc;
    $$("#sc option").forEach(o => { const n = o.value ? base.filter(s => s.category === o.value).length : base.length;
      o.textContent = (o.value ? catIcon(o.value) + " " + catName(o.value) : t("sch_all")) + " (" + n + ")"; });
    // Category chips: one category at a time; the chosen one is highlighted and only its schemes are listed.
    $$("#scc .chip").forEach(b => { const c = b.dataset.c, on = c === (SCH.cat || ""); b.classList.toggle("on", on); b.setAttribute("aria-pressed", on);
      b.querySelector("small").textContent = "(" + (c ? base.filter(s => s.category === c).length : base.length) + ")"; });
    $("#sc").value = SCH.cat || "";
    $("#scount").textContent = t("sch_count", { n: list.length });
    $("#slist").innerHTML = (SCH.cat ? `<button type="button" class="btn o sm mb" id="scall">← ${t("sch_all")}</button>` : "") + cats.filter(c => list.some(s => s.category === c)).map(c => `<h2 class="sch-h">${SCH.cat ? `${catIcon(c)} ${esc(catName(c))}` : `<a href="#schemes" class="sch-hl" data-c="${esc(c)}">${catIcon(c)} ${esc(catName(c))} <small>→</small></a>`}</h2><div class="sgrid" data-clamp="${SCH.cat || SCH.q ? 0 : 3}">${list.filter(s => s.category === c).map(s => schemeCard(s, mine)).join("")}</div>`).join("");
    $("#sempty").hidden = !!list.length;
    phoneClamp($("#slist"));
  };
  draw(); bindCards($("#slist"));
  let tm; $("#sq").addEventListener("input", e => { clearTimeout(tm); tm = setTimeout(() => { SCH.q = e.target.value; draw(); }, 150); });
  $("#sc").addEventListener("change", e => { SCH.cat = e.target.value; draw(); });
  const pickCat = c => { SCH.cat = c; draw(); $("#scount").scrollIntoView({ behavior: "smooth", block: "start" }); };
  $("#scc").addEventListener("click", e => { const b = e.target.closest(".chip"); if (b) pickCat(b.dataset.c); });
  $("#slist").addEventListener("click", e => { const h = e.target.closest(".sch-hl"); if (h) { e.preventDefault(); pickCat(h.dataset.c); return; }
    if (e.target.closest("#scall")) pickCat(""); });
  $("#sl").addEventListener("change", e => { SCH.lvl = e.target.value; draw(); });
  $("#sau").addEventListener("click", e => { const b = e.target.closest(".chip"); if (!b) return;
    if (b.id === "sfr") { SCH.fresh = !SCH.fresh; b.classList.toggle("on", SCH.fresh); } else { SCH.aud = b.dataset.a; $$("#sau .chip[data-a]").forEach(x => x.classList.toggle("on", x === b)); } draw(); });
  const add = $("#sadd"); if (add) add.addEventListener("click", () => schemeEditor(null));
  const apps = $("#sapps"); if (apps) apps.addEventListener("click", () => schemeRequests());
  const hid = $("#shid"); if (hid) hid.addEventListener("click", () => {
    const b = openDlg(t("sch_hidden"), `<p class="hint">${t("sch_hidden_hint")}</p>${d.hidden.map(x => `<div class="li"><span><b>${esc(x.name)}</b><br><small>${esc(catName(x.category))}</small></span><span class="nw"><button class="btn o sm shr" data-id="${x.id}" type="button">${t("sch_restore")}</button>${ME.role === "admin" ? ` <button class="rowbtn shp" data-id="${x.id}" type="button">${t("sch_purge")}</button>` : ""}</span></div>`).join("")}`);
    b.onclick = async e => { const r = e.target.closest(".shr"), p = e.target.closest(".shp"); if (!r && !p) return; if (p && !confirm(t("confirm_remove"))) return;
      try { if (r) await api(`/api/schemes/${r.dataset.id}/restore`, { method: "POST" }); else await api(`/api/schemes/${p.dataset.id}?purge=1`, { method: "DELETE" }); dlg.close(); toast(t("saved")); render(); } catch (err) { toast(err.message, true); } }; });
  translateSchemes(d.schemes, alive, draw);
}
async function schemeDetail(v, id, alive) {
  const s = await api(`/api/schemes/${id}?lang=${LANG}`); if (!alive()) return;
  const T = k => (s.tr && s.tr[k]) || s[k];
  const sec = (k, title) => s[k] ? `<div class="card mt"><h3>${title}</h3><p class="pre">${esc(T(k))}</p>${s.tr && s.tr[k] && s.tr[k] !== s[k] ? `<details><summary class="muted">${t("sch_english")}</summary><p class="pre">${esc(s[k])}</p></details>` : ""}</div>` : "";
  const a = s.my_application, open = a && !["Approved", "Rejected"].includes(a.status);
  const why = schemeWhy(s), auds = (s.audience || "").split(" ").filter(x => SAUD.includes(x));
  v.innerHTML = page(T("name"), "", `<p><a class="btn o sm" href="#schemes">← ${t("sch_back")}</a></p>
   <div class="card sch-top"><div class="mini"><span class="pill">${catIcon(s.category)} ${esc(catName(s.category))}</span><span class="pill">${esc(levelName(s.level))}</span>${s.gp_name ? `<span class="pill">${esc(s.gp_name)}</span>` : ""}${stPill(s.status)}${isNew(s) ? `<span class="snew">${t("sch_new")}</span>` : ""}${s.active ? "" : pill("b", t("sch_hidden"))}</div>
     ${T("name") !== s.name ? `<p class="muted">${esc(s.name)}</p>` : ""}${s.benefit ? `<p class="sben big">✅ ${esc(T("benefit"))}</p>` : ""}<p class="lead">${esc(T("summary"))}</p>${s.department ? `<p class="muted">${esc(T("department"))}</p>` : ""}
     ${auds.length || why.length ? `<div class="swhy">${auds.map(x => `<i>${SAUD_ICON[x]} ${esc(t("aud_" + x))}</i>`).join("")}${why.map(w => `<i>✓ ${esc(w)}</i>`).join("")}</div>` : ""}
     ${s.status === "automatic" ? `<p class="hint">ℹ️ ${t("sst_automatic_hint")}</p>` : s.status === "announced" ? `<p class="hint">ℹ️ ${t("sst_announced_hint")}</p>` : s.status === "closed" ? `<p class="hint">ℹ️ ${t("sst_closed_hint")}</p>` : ""}
     <div class="cta">${s.apply_url ? `<a class="btn p" href="${esc(s.apply_url)}" target="_blank" rel="noopener">${t(s.status === "automatic" ? "sch_official_site" : "sch_apply")} ↗</a>` : ""}${ME && ME.role === "citizen" && !open ? `<button class="btn s" id="shelp" type="button">${t("sch_help")}</button>` : ""}${!ME ? `<a class="btn o" href="#login">${t("sch_login_help")}</a>` : ""}${s.can_edit ? `<button class="btn o" id="sedit" type="button">${t("edit")}</button><button class="btn danger" id="sdel" type="button">${t("remove")}</button>` : ""}</div>
     ${s.apply_url ? `<p class="hint">${t("sch_official_site")}: <a href="${esc(s.apply_url)}" target="_blank" rel="noopener" class="brk">${esc(s.apply_url)}</a></p>` : ""}
     ${a ? `<div class="mine"><b>${t("sch_your_request")}:</b> ${sasPill(a.status)} <small class="muted">${esc(fDT(a.updated_at))}</small>${a.reply ? `<br>${esc(a.reply)}` : ""}</div>` : ""}
     ${s.tr && !s.tr_complete ? `<p class="hint">${t("sch_tr_partial")}</p>` : ""}</div>
   ${sec("benefits", "🎁 " + t("sch_benefits"))}${sec("eligibility", "✅ " + t("sch_eligibility"))}${sec("documents", "📄 " + t("sch_documents"))}${sec("how_to_apply", "📝 " + t("sch_how"))}
   ${s.source_url ? `<p class="hint mt">${t("sch_source")}: <a href="${esc(s.source_url)}" target="_blank" rel="noopener" class="brk">${esc(s.source_url)}</a> ${t("sch_rules_change")}</p>` : ""}`);
  const h = $("#shelp"); if (h) h.addEventListener("click", () => { const b = openDlg(t("sch_help"), `<form id="shf"><p class="hint">${t("sch_help_hint")}</p><label for="sh_n">${t("sch_help_note")}</label><textarea id="sh_n" maxlength="1000"></textarea><button class="btn p mt">${t("sch_help_send")}</button><div class="msg" id="shm"></div></form>`);
    $("#shf", b).addEventListener("submit", e => { e.preventDefault(); busy(e.target, async () => { try { await api(`/api/schemes/${id}/apply`, { method: "POST", body: { note: $("#sh_n").value.trim() } }); dlg.close(); toast(t("sch_help_sent")); render(); } catch (err) { say($("#shm"), false, esc(err.message)); } }); }); });
  const ed = $("#sedit"); if (ed) ed.addEventListener("click", () => schemeEditor(s));
  const dl = $("#sdel"); if (dl) dl.addEventListener("click", async () => { if (!confirm(t("sch_hide_q"))) return; try { await api("/api/schemes/" + id, { method: "DELETE" }); toast(t("saved")); location.hash = "schemes"; } catch (err) { toast(err.message, true); } });
}
function schemeEditor(s) {
  const x = s || { name: "", category: SCH.cat || "Other", level: "Central", department: "", summary: "", benefits: "", eligibility: "", documents: "", how_to_apply: "", apply_url: "", source_url: "", tags: "", benefit: "", audience: "", status: "open", updated_on: "", rules: {}, gp_id: null };
  const R = x.rules || {}, A = (x.audience || "").split(" ");
  const cats = SCH.cats.includes(x.category) ? SCH.cats : SCH.cats.concat([x.category]);
  const fld = (k, lbl, ta, max) => `<label for="se_${k}">${lbl}</label>${ta ? `<textarea id="se_${k}" maxlength="${max}" rows="4">${esc(x[k] || "")}</textarea>` : `<input id="se_${k}" maxlength="${max}" value="${esc(x[k] || "")}">`}`;
  const num = (k, lbl) => `<div><label for="sr_${k}">${lbl}</label><input id="sr_${k}" type="number" min="0" inputmode="numeric" value="${R[k] ?? ""}"></div>`;
  const b = openDlg(s ? t("sch_edit") : t("sch_add"), `<form id="sef">${fld("name", t("sch_f_name"), 0, 160)}
    <div class="g2"><div><label for="se_category">${t("category")}</label><select id="se_category">${cats.map(c => `<option value="${esc(c)}"${c === x.category ? " selected" : ""}>${esc(catName(c))}</option>`).join("")}</select></div>
    <div><label for="se_level">${t("sch_f_level")}</label><select id="se_level">${["Central", "Tamil Nadu", "Central + Tamil Nadu", "Panchayat"].map(l => `<option value="${l}"${l === x.level ? " selected" : ""}>${esc(levelName(l))}</option>`).join("")}</select></div></div>
    ${fld("benefit", t("sch_f_benefit"), 0, 140)}${fld("department", t("sch_f_dept"), 0, 200)}${fld("summary", t("sch_f_summary"), 1, 400)}${fld("benefits", t("sch_benefits"), 1, 3000)}${fld("eligibility", t("sch_eligibility"), 1, 3000)}${fld("documents", t("sch_documents"), 1, 1500)}${fld("how_to_apply", t("sch_how"), 1, 2000)}
    ${fld("apply_url", t("sch_f_apply"), 0, 400)}${fld("source_url", t("sch_f_source"), 0, 400)}${fld("tags", t("sch_f_tags"), 0, 300)}
    <div class="g2"><div><label for="se_status">${t("status")}</label><select id="se_status">${["open", "automatic", "announced", "closed"].map(k => `<option value="${k}"${k === (x.status || "open") ? " selected" : ""}>${esc(t("sst_" + k))}</option>`).join("")}</select></div><div><label for="se_updated_on">${t("sch_f_updated")}</label><input id="se_updated_on" type="month" value="${esc(x.updated_on || "")}"></div></div>
    <fieldset class="card mt"><legend>${t("sch_for_who")}</legend><div class="chips">${SAUD.map(a => `<label><input type="checkbox" class="se_aud" value="${a}"${A.includes(a) ? " checked" : ""}> ${SAUD_ICON[a]} ${esc(t("aud_" + a))}</label>`).join("")}</div></fieldset>
    <fieldset class="card mt"><legend>${t("sch_f_rules")}</legend><p class="hint">${t("sch_f_rules_hint")}</p>
      <div class="g2">${num("age_min", t("sch_r_age_min"))}${num("age_max", t("sch_r_age_max"))}</div><div class="g2">${num("income_max", t("sch_r_income"))}
      <div><label for="sr_gender">${t("gender")}</label><select id="sr_gender"><option value="">${t("el_any")}</option><option value="female"${R.gender === "female" ? " selected" : ""}>${t("g_female")}</option><option value="male"${R.gender === "male" ? " selected" : ""}>${t("g_male")}</option></select></div></div>
      <div class="g2"><div><label for="sr_area">${t("el_area")}</label><select id="sr_area"><option value="">${t("el_any")}</option><option value="rural"${R.area === "rural" ? " selected" : ""}>${t("el_rural")}</option><option value="urban"${R.area === "urban" ? " selected" : ""}>${t("el_urban")}</option></select></div>
      <div><label>&nbsp;</label><label class="check"><input type="checkbox" id="sr_tn"${R.tn_only ? " checked" : ""}> ${t("why_tn")}</label><label class="check"><input type="checkbox" id="sr_bpl"${R.bpl ? " checked" : ""}> ${t("why_bpl")}</label></div></div>
      <p class="hint">${t("el_occ")}</p><div class="chips">${SOCC.map(o => `<label><input type="checkbox" class="sr_occ" value="${o}"${(R.occupations || []).includes(o) ? " checked" : ""}> ${esc(t("occ_" + o))}</label>`).join("")}</div>
      <p class="hint">${t("el_cat")}</p><div class="chips">${[["sc", "SC"], ["st", "ST"], ["obc", "BC / MBC / OBC"]].map(([c, l]) => `<label><input type="checkbox" class="sr_cat" value="${c}"${(R.categories || []).includes(c) ? " checked" : ""}> ${l}</label>`).join("")}</div></fieldset>
    <label class="check"><input type="checkbox" id="se_local"${x.gp_id ? " checked" : ""}${s && ME.role !== "admin" ? " disabled" : ""}> ${t("sch_f_local")}</label>
    <button class="btn p mt">${t("save")}</button><div class="msg" id="sem"></div></form>`, true);
  $("#sef", b).addEventListener("submit", e => { e.preventDefault();
    const body = {}; ["name", "category", "level", "department", "summary", "benefits", "eligibility", "documents", "how_to_apply", "apply_url", "source_url", "tags", "benefit", "status", "updated_on"].forEach(k => { body[k] = $("#se_" + k, b).value.trim(); });
    body.audience = $$(".se_aud", b).filter(i => i.checked).map(i => i.value).join(" ");
    const rules = {}; ["age_min", "age_max", "income_max"].forEach(k => { const val = $("#sr_" + k, b).value; if (val !== "") rules[k] = +val; });
    if ($("#sr_gender", b).value) rules.gender = $("#sr_gender", b).value; if ($("#sr_area", b).value) rules.area = $("#sr_area", b).value;
    if ($("#sr_tn", b).checked) rules.tn_only = true; if ($("#sr_bpl", b).checked) rules.bpl = true;
    const occ = $$(".sr_occ", b).filter(i => i.checked).map(i => i.value), cat = $$(".sr_cat", b).filter(i => i.checked).map(i => i.value);
    if (occ.length) rules.occupations = occ; if (cat.length) rules.categories = cat; body.rules = rules;
    body.panchayat_only = $("#se_local", b).checked;
    if (body.name.length < 3) return say($("#sem"), false, t("sch_v_name")); if (body.summary.length < 10) return say($("#sem"), false, t("sch_v_summary")); if (body.benefits.length < 5) return say($("#sem"), false, t("sch_v_benefits"));
    if ((body.apply_url && !/^https:\/\//.test(body.apply_url)) || (body.source_url && !/^https:\/\//.test(body.source_url))) return say($("#sem"), false, t("sch_v_url"));
    busy(e.target, async () => { try { const r = await api(s ? "/api/schemes/" + s.id : "/api/schemes", { method: s ? "PUT" : "POST", body }); dlg.close(); toast(t("saved")); const nid = s ? s.id : r.id; if (location.hash === "#schemes?id=" + nid) render(); else location.hash = "schemes?id=" + nid; } catch (err) { say($("#sem"), false, esc(err.message)); } }); });
}
async function schemeRequests() {
  const b = openDlg(ME.role === "citizen" ? t("sch_my_requests") : t("sch_requests"), `<div id="srq">${t("loading")}</div>`, true);
  const load = async () => { let d; try { d = await api("/api/scheme-applications"); } catch (e) { $("#srq", b).innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; return; }
    const off = ME.role !== "citizen";
    $("#srq", b).innerHTML = d.applications.length ? d.applications.map(a => `<div class="li srq"><span><b>${esc(a.scheme)}</b> ${sasPill(a.status)}<br><small class="muted">${off ? esc(a.citizen) + (a.ward ? " · " + t("ward") + " " + esc(a.ward) : "") + (a.mobile ? " · " + esc(a.mobile) : "") + (a.gp ? " · " + esc(a.gp) : "") + " · " : ""}${esc(fDT(a.created_at))}</small>${a.note ? `<br>${ut(a.note)}` : ""}${a.reply ? `<br><small>↳ ${esc(a.reply)}</small>` : ""}</span>
      ${off ? `<span class="mini"><select class="sas" data-id="${a.id}" aria-label="${esc(t("status"))}">${d.statuses.map(st => `<option value="${esc(st)}"${st === a.status ? " selected" : ""}>${esc(t(sasKey(st)))}</option>`).join("")}</select><input class="sar" data-id="${a.id}" maxlength="1000" placeholder="${esc(t("sch_reply"))}" aria-label="${esc(t("sch_reply"))}"><button class="btn p sm sasv" data-id="${a.id}" type="button">${t("save")}</button></span>` : `<a class="btn o sm" href="#schemes?id=${a.scheme_id}">${t("sch_open")}</a>`}</div>`).join("") : empty(t("sch_no_requests"));
  };
  b.onclick = async e => { const sv = e.target.closest(".sasv"); if (!sv) { if (e.target.closest("a")) dlg.close(); return; } const i = sv.dataset.id;
    try { await api("/api/scheme-applications/" + i, { method: "PATCH", body: { status: $(`.sas[data-id="${i}"]`, b).value, reply: $(`.sar[data-id="${i}"]`, b).value.trim() } }); toast(t("saved")); load(); } catch (err) { toast(err.message, true); } };
  load();
}

// ------------------------------------------------------------------ install app
async function pgApp(v) {
  const url = location.origin + "/";
  v.innerHTML = page(t("n_app"), t("app_sub"), `<div class="app-grid"><div class="card"><h3>${t("install_steps")}</h3><ol class="steps"><li>${t("inst1")}</li><li>${t("inst2")}</li><li>${t("inst3")}</li></ol>${isInstalled() ? `<div class="msg show ok mt">${t("app_installed_ok")}</div>` : ""}<div class="mini mt"><button class="btn s installBtn" type="button">${ic("phone2")}${t("download_app")}</button><button class="btn o" id="cpl" type="button">${t("copy_link")}</button></div></div>
    <div class="card center"><div class="qr" id="qr"></div><b>${t("scan_install")}</b><small class="muted brk">${esc(url)}</small></div></div>`);
  try { $("#qr").innerHTML = qrSvg(url, 5); } catch (e) {}
  $("#cpl").addEventListener("click", async e => { try { await navigator.clipboard.writeText(url); e.target.textContent = t("copied"); } catch (er) { e.target.textContent = url; } });
  bindInstall();
}
const qrSvg = (txt, cell) => { const q = qrcode(0, "M"); q.addData(txt); q.make(); return q.createSvgTag({ cellSize: cell, margin: 2, scalable: true }); };
let deferred = null;
const UA = navigator.userAgent, isIOS = /iphone|ipad|ipod/i.test(UA) || (/macintosh/i.test(UA) && navigator.maxTouchPoints > 1);
const isPhone = isIOS || /android|mobile/i.test(UA);
const standalone = ["standalone", "fullscreen", "minimal-ui", "window-controls-overlay"].some(m => matchMedia(`(display-mode: ${m})`).matches) || navigator.standalone === true;
// Installed? Inside the app itself, or once this browser saw it installed (the app and the browser share this storage on
// Android and on computers). "Download App" is then hidden everywhere. Chrome only offers to install when it is NOT
// installed, so that offer clears the mark again (the app was removed).
const isInstalled = () => document.documentElement.classList.contains("installed");
function setInstalled(on) {
  store.set("sp_installed", on ? 1 : 0);
  if (isInstalled() === !!on) return;
  document.documentElement.classList.toggle("installed", !!on);
  if ($("#navList") && $("#navList").children.length) buildNav();
}
document.documentElement.classList.toggle("installed", standalone || !!store.get("sp_installed", 0));
if (standalone) store.set("sp_installed", 1);
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); deferred = e; if (!standalone) setInstalled(false); });
window.addEventListener("appinstalled", () => { deferred = null; setInstalled(true); toast(t("app_installed_ok")); });
if (!standalone && navigator.getInstalledRelatedApps) navigator.getInstalledRelatedApps().then(a => { if (a && a.length) setInstalled(true); }).catch(() => {});
function installSteps() {
  if (isIOS) return [t("ios1"), t("ios2"), t("ios3")];
  if (/android/i.test(UA)) return [t("and1"), t("and2"), t("and3")];
  if (/firefox/i.test(UA)) return [t("pc_firefox")];
  if (/safari/i.test(UA) && !/chrome|chromium|edg/i.test(UA)) return [t("pc_safari")];
  return [t("pc1"), t("pc2"), t("pc3")];
}
function bindInstall() { $$(".installBtn").forEach(b => { if (b.dataset.bound) return; b.dataset.bound = 1; b.addEventListener("click", async () => {
  if (standalone) return openDlg(t("brand_name"), `<p>${t("already_installed")}</p>`);
  if (deferred) { deferred.prompt(); const r = await deferred.userChoice; deferred = null; if (r.outcome === "accepted") return; }
  let qr = ""; try { qr = qrSvg(location.origin + "/", 5); } catch (e) {}
  const steps = `<ol class="steps">${installSteps().map(x => `<li>${x}</li>`).join("")}</ol>`;
  openDlg(t("download_app"), isPhone ? `<div class="center"><div class="qr">${qr}</div><p><b>${t("scan_install")}</b></p></div>${steps}`
    : `<p><b>${t("pc_title")}</b></p>${steps}<div class="center mt"><div class="qr">${qr}</div><p class="mini">${t("scan_install")}</p></div>`); }); }); }

// ------------------------------------------------------------------ chrome: language, accessibility, start
$$(".langSel").forEach(s => { s.innerHTML = LANG_ORDER.filter(k => I18N[k]).map(k => `<option value="${k}" lang="${k}">${k === "en" ? "English" : I18N[k]._name + " - " + I18N[k]._en}</option>`).join(""); s.addEventListener("change", async e => { const l = e.target.value; await loadLang(l); LANG = l; store.set("sp_lang", LANG); applyLang(); render(); }); });
let fs = store.get("sp_fs", 1); const setFs = x => { fs = Math.min(1.3, Math.max(0.875, x)); document.documentElement.style.setProperty("--fs", fs); store.set("sp_fs", fs); }; setFs(fs);
$("#fsm").addEventListener("click", () => setFs(fs - 0.0625)); $("#fs0").addEventListener("click", () => setFs(1)); $("#fsp").addEventListener("click", () => setFs(fs + 0.0625));
// Contrast mode and the light/dark choice are remembered on this device (applied early in head.html).
const hcBtn = $("#hcb"); hcBtn.setAttribute("aria-pressed", document.documentElement.classList.contains("hc"));
hcBtn.addEventListener("click", () => { const on = document.documentElement.classList.toggle("hc"); hcBtn.setAttribute("aria-pressed", on); store.set("sp_hc", on); });
// Light/dark: follows the phone's setting until the person picks one. Only the page background and text swap; brand colours stay.
const darkMQ = matchMedia("(prefers-color-scheme: dark)");
const isDark = () => (document.documentElement.dataset.theme || (darkMQ.matches ? "dark" : "light")) === "dark";
// Two buttons share this: the labelled one in the top bar and the icon-only sun/moon in the header on phones.
const showTheme = () => { const d = isDark(), k = d ? "light_mode" : "dark_mode"; ["#thb", "#thb2"].forEach(q => { const b = $(q); if (!b) return; b.setAttribute("aria-pressed", !d); b.querySelector(".thi").textContent = d ? "☀" : "☾"; const l = b.querySelector("[data-i]"); if (l) { l.dataset.i = k; l.textContent = t(k); } else { b.dataset.ia = k; b.setAttribute("aria-label", t(k)); b.title = t(k); } }); };
["#thb", "#thb2"].forEach(q => $(q) && $(q).addEventListener("click", () => { const n = isDark() ? "light" : "dark"; document.documentElement.dataset.theme = n; store.set("sp_theme", n); showTheme(); }));
darkMQ.addEventListener && darkMQ.addEventListener("change", showTheme); showTheme();
bindInstall();
if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) navigator.serviceWorker.register("/sw.js").catch(() => {});
applyLang();
(async () => { try { ME = (await api("/api/auth/me")).user; } catch (e) { ME = null; } render(); if (ME && ME.must_change_pw) pwDialog(true); offlineBar(); syncOffline(); })();

/* Health ReportMate: translations of the new Sabha-integration labels (navigation, headings).
   ReportMate's own built-in packs (backend/health_reportmate/i18n/packs) cover the rest. Native-speaker review recommended. */
const HRM_EXTRA = {
 "hi": {
  "Health Dashboard": "स्वास्थ्य डैशबोर्ड",
  "Upload Medical Report": "मेडिकल रिपोर्ट अपलोड करें",
  "My Medical Reports": "मेरी मेडिकल रिपोर्ट",
  "Health Trends": "स्वास्थ्य रुझान",
  "AI Health Assistant": "AI स्वास्थ्य सहायक",
  "Family Health Profiles": "परिवार स्वास्थ्य प्रोफ़ाइल",
  "Doctor Visit Summary": "डॉक्टर विज़िट सारांश",
  "Appointments": "अपॉइंटमेंट",
  "Medicine Reminders": "दवा रिमाइंडर",
  "Repeat Test Reminders": "दोबारा जांच रिमाइंडर",
  "Health Privacy Settings": "स्वास्थ्य गोपनीयता सेटिंग",
  "Your Health, Your Understanding": "आपका स्वास्थ्य, आपकी समझ",
  "Back to MeiKural Sabha": "मेयकुरल सभा पर वापस",
  "More": "और",
  "Lock health records": "स्वास्थ्य रिकॉर्ड लॉक करें",
  "Health PIN": "स्वास्थ्य PIN",
  "Share reports": "रिपोर्ट साझा करें",
  "Everyone": "सभी",
  "Add reminder": "रिमाइंडर जोड़ें",
  "Panchayat health camps": "पंचायत स्वास्थ्य शिविर",
  "Register": "पंजीकरण करें",
  "Registered": "पंजीकृत",
  "Delete all my health data": "मेरा सारा स्वास्थ्य डेटा हटाएं",
  "Download all my health data": "मेरा सारा स्वास्थ्य डेटा डाउनलोड करें"
 },
 "ta": {
  "Health Dashboard": "உடல்நல டாஷ்போர்டு",
  "Upload Medical Report": "மருத்துவ அறிக்கையைப் பதிவேற்று",
  "My Medical Reports": "என் மருத்துவ அறிக்கைகள்",
  "Health Trends": "உடல்நலப் போக்குகள்",
  "AI Health Assistant": "AI உடல்நல உதவியாளர்",
  "Family Health Profiles": "குடும்ப உடல்நல விவரங்கள்",
  "Doctor Visit Summary": "மருத்துவர் சந்திப்புச் சுருக்கம்",
  "Appointments": "சந்திப்புகள்",
  "Medicine Reminders": "மருந்து நினைவூட்டல்கள்",
  "Repeat Test Reminders": "மறுபரிசோதனை நினைவூட்டல்கள்",
  "Health Privacy Settings": "உடல்நல தனியுரிமை அமைப்புகள்",
  "Your Health, Your Understanding": "உங்கள் உடல்நலம், உங்கள் புரிதல்",
  "Back to MeiKural Sabha": "சபா பிரமாணுக்குத் திரும்பு",
  "More": "மேலும்",
  "Lock health records": "உடல்நலப் பதிவுகளைப் பூட்டு",
  "Health PIN": "உடல்நல PIN",
  "Share reports": "அறிக்கைகளைப் பகிர்",
  "Everyone": "அனைவரும்",
  "Add reminder": "நினைவூட்டலைச் சேர்",
  "Panchayat health camps": "பஞ்சாயத்து மருத்துவ முகாம்கள்",
  "Register": "பதிவு செய்",
  "Registered": "பதிவு செய்யப்பட்டது",
  "Delete all my health data": "என் எல்லா உடல்நலத் தரவையும் நீக்கு",
  "Download all my health data": "என் எல்லா உடல்நலத் தரவையும் பதிவிறக்கு"
 },
 "te": {
  "Health Dashboard": "ఆరోగ్య డాష్‌బోర్డ్",
  "Upload Medical Report": "వైద్య నివేదికను అప్‌లోడ్ చేయండి",
  "My Medical Reports": "నా వైద్య నివేదికలు",
  "Health Trends": "ఆరోగ్య ధోరణులు",
  "AI Health Assistant": "AI ఆరోగ్య సహాయకుడు",
  "Family Health Profiles": "కుటుంబ ఆరోగ్య ప్రొఫైల్‌లు",
  "Doctor Visit Summary": "డాక్టర్ సందర్శన సారాంశం",
  "Appointments": "అపాయింట్‌మెంట్లు",
  "Medicine Reminders": "మందుల రిమైండర్లు",
  "Repeat Test Reminders": "మళ్లీ పరీక్ష రిమైండర్లు",
  "Health Privacy Settings": "ఆరోగ్య గోప్యత సెట్టింగ్‌లు",
  "Your Health, Your Understanding": "మీ ఆరోగ్యం, మీ అవగాహన",
  "Back to MeiKural Sabha": "సభ ప్రమాణ్‌కు తిరిగి వెళ్ళు",
  "More": "మరిన్ని",
  "Lock health records": "ఆరోగ్య రికార్డులను లాక్ చేయండి",
  "Health PIN": "ఆరోగ్య PIN",
  "Share reports": "నివేదికలను పంచుకోండి",
  "Everyone": "అందరూ",
  "Add reminder": "రిమైండర్ జోడించండి",
  "Panchayat health camps": "పంచాయతీ ఆరోగ్య శిబిరాలు",
  "Register": "నమోదు చేయండి",
  "Registered": "నమోదైంది",
  "Delete all my health data": "నా మొత్తం ఆరోగ్య డేటాను తొలగించండి",
  "Download all my health data": "నా మొత్తం ఆరోగ్య డేటాను డౌన్‌లోడ్ చేయండి"
 },
 "kn": {
  "Health Dashboard": "ಆರೋಗ್ಯ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್",
  "Upload Medical Report": "ವೈದ್ಯಕೀಯ ವರದಿ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ",
  "My Medical Reports": "ನನ್ನ ವೈದ್ಯಕೀಯ ವರದಿಗಳು",
  "Health Trends": "ಆರೋಗ್ಯ ಪ್ರವೃತ್ತಿಗಳು",
  "AI Health Assistant": "AI ಆರೋಗ್ಯ ಸಹಾಯಕ",
  "Family Health Profiles": "ಕುಟುಂಬ ಆರೋಗ್ಯ ಪ್ರೊಫೈಲ್‌ಗಳು",
  "Doctor Visit Summary": "ವೈದ್ಯರ ಭೇಟಿ ಸಾರಾಂಶ",
  "Appointments": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳು",
  "Medicine Reminders": "ಔಷಧ ಜ್ಞಾಪನೆಗಳು",
  "Repeat Test Reminders": "ಮರುಪರೀಕ್ಷೆ ಜ್ಞಾಪನೆಗಳು",
  "Health Privacy Settings": "ಆರೋಗ್ಯ ಗೌಪ್ಯತೆ ಸೆಟ್ಟಿಂಗ್‌ಗಳು",
  "Your Health, Your Understanding": "ನಿಮ್ಮ ಆರೋಗ್ಯ, ನಿಮ್ಮ ತಿಳುವಳಿಕೆ",
  "Back to MeiKural Sabha": "ಮೆಯ್‌ಕುರಲ್ ಸಭಾ‌ಗೆ ಹಿಂತಿರುಗಿ",
  "More": "ಇನ್ನಷ್ಟು",
  "Lock health records": "ಆರೋಗ್ಯ ದಾಖಲೆಗಳನ್ನು ಲಾಕ್ ಮಾಡಿ",
  "Health PIN": "ಆರೋಗ್ಯ PIN",
  "Share reports": "ವರದಿಗಳನ್ನು ಹಂಚಿಕೊಳ್ಳಿ",
  "Everyone": "ಎಲ್ಲರೂ",
  "Add reminder": "ಜ್ಞಾಪನೆ ಸೇರಿಸಿ",
  "Panchayat health camps": "ಪಂಚಾಯತ್ ಆರೋಗ್ಯ ಶಿಬಿರಗಳು",
  "Register": "ನೋಂದಾಯಿಸಿ",
  "Registered": "ನೋಂದಾಯಿಸಲಾಗಿದೆ",
  "Delete all my health data": "ನನ್ನ ಎಲ್ಲಾ ಆರೋಗ್ಯ ಡೇಟಾ ಅಳಿಸಿ",
  "Download all my health data": "ನನ್ನ ಎಲ್ಲಾ ಆರೋಗ್ಯ ಡೇಟಾ ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ"
 },
 "ml": {
  "Health Dashboard": "ആരോഗ്യ ഡാഷ്‌ബോർഡ്",
  "Upload Medical Report": "മെഡിക്കൽ റിപ്പോർട്ട് അപ്‌ലോഡ് ചെയ്യുക",
  "My Medical Reports": "എന്റെ മെഡിക്കൽ റിപ്പോർട്ടുകൾ",
  "Health Trends": "ആരോഗ്യ പ്രവണതകൾ",
  "AI Health Assistant": "AI ആരോഗ്യ സഹായി",
  "Family Health Profiles": "കുടുംബ ആരോഗ്യ പ്രൊഫൈലുകൾ",
  "Doctor Visit Summary": "ഡോക്ടർ സന്ദർശന സംഗ്രഹം",
  "Appointments": "അപ്പോയിന്റ്മെന്റുകൾ",
  "Medicine Reminders": "മരുന്ന് ഓർമ്മപ്പെടുത്തലുകൾ",
  "Repeat Test Reminders": "വീണ്ടും പരിശോധന ഓർമ്മപ്പെടുത്തലുകൾ",
  "Health Privacy Settings": "ആരോഗ്യ സ്വകാര്യത ക്രമീകരണങ്ങൾ",
  "Your Health, Your Understanding": "നിങ്ങളുടെ ആരോഗ്യം, നിങ്ങളുടെ അറിവ്",
  "Back to MeiKural Sabha": "സഭ പ്രമാണിലേക്ക് മടങ്ങുക",
  "More": "കൂടുതൽ",
  "Lock health records": "ആരോഗ്യ രേഖകൾ ലോക്ക് ചെയ്യുക",
  "Health PIN": "ആരോഗ്യ PIN",
  "Share reports": "റിപ്പോർട്ടുകൾ പങ്കിടുക",
  "Everyone": "എല്ലാവരും",
  "Add reminder": "ഓർമ്മപ്പെടുത്തൽ ചേർക്കുക",
  "Panchayat health camps": "പഞ്ചായത്ത് ആരോഗ്യ ക്യാമ്പുകൾ",
  "Register": "രജിസ്റ്റർ ചെയ്യുക",
  "Registered": "രജിസ്റ്റർ ചെയ്തു",
  "Delete all my health data": "എന്റെ എല്ലാ ആരോഗ്യ ഡാറ്റയും ഇല്ലാതാക്കുക",
  "Download all my health data": "എന്റെ എല്ലാ ആരോഗ്യ ഡാറ്റയും ഡൗൺലോഡ് ചെയ്യുക"
 },
 "bn": {
  "Health Dashboard": "স্বাস্থ্য ড্যাশবোর্ড",
  "Upload Medical Report": "মেডিকেল রিপোর্ট আপলোড করুন",
  "My Medical Reports": "আমার মেডিকেল রিপোর্ট",
  "Health Trends": "স্বাস্থ্যের প্রবণতা",
  "AI Health Assistant": "AI স্বাস্থ্য সহায়ক",
  "Family Health Profiles": "পরিবারের স্বাস্থ্য প্রোফাইল",
  "Doctor Visit Summary": "ডাক্তার দেখানোর সারাংশ",
  "Appointments": "অ্যাপয়েন্টমেন্ট",
  "Medicine Reminders": "ওষুধের রিমাইন্ডার",
  "Repeat Test Reminders": "আবার পরীক্ষার রিমাইন্ডার",
  "Health Privacy Settings": "স্বাস্থ্য গোপনীয়তা সেটিংস",
  "Your Health, Your Understanding": "আপনার স্বাস্থ্য, আপনার বোঝাপড়া",
  "Back to MeiKural Sabha": "মেইকুরাল সভাে ফিরে যান",
  "More": "আরও",
  "Lock health records": "স্বাস্থ্য রেকর্ড লক করুন",
  "Health PIN": "স্বাস্থ্য PIN",
  "Share reports": "রিপোর্ট শেয়ার করুন",
  "Everyone": "সবাই",
  "Add reminder": "রিমাইন্ডার যোগ করুন",
  "Panchayat health camps": "পঞ্চায়েত স্বাস্থ্য শিবির",
  "Register": "নাম নথিভুক্ত করুন",
  "Registered": "নথিভুক্ত",
  "Delete all my health data": "আমার সব স্বাস্থ্য তথ্য মুছুন",
  "Download all my health data": "আমার সব স্বাস্থ্য তথ্য ডাউনলোড করুন"
 },
 "mr": {
  "Health Dashboard": "आरोग्य डॅशबोर्ड",
  "Upload Medical Report": "वैद्यकीय अहवाल अपलोड करा",
  "My Medical Reports": "माझे वैद्यकीय अहवाल",
  "Health Trends": "आरोग्य कल",
  "AI Health Assistant": "AI आरोग्य सहाय्यक",
  "Family Health Profiles": "कुटुंब आरोग्य प्रोफाइल",
  "Doctor Visit Summary": "डॉक्टर भेट सारांश",
  "Appointments": "अपॉइंटमेंट",
  "Medicine Reminders": "औषध स्मरणपत्रे",
  "Repeat Test Reminders": "पुन्हा तपासणी स्मरणपत्रे",
  "Health Privacy Settings": "आरोग्य गोपनीयता सेटिंग्ज",
  "Your Health, Your Understanding": "तुमचे आरोग्य, तुमची समज",
  "Back to MeiKural Sabha": "मेयकुरल सभावर परत",
  "More": "आणखी",
  "Lock health records": "आरोग्य नोंदी लॉक करा",
  "Health PIN": "आरोग्य PIN",
  "Share reports": "अहवाल शेअर करा",
  "Everyone": "सर्वजण",
  "Add reminder": "स्मरणपत्र जोडा",
  "Panchayat health camps": "पंचायत आरोग्य शिबिरे",
  "Register": "नोंदणी करा",
  "Registered": "नोंदणीकृत",
  "Delete all my health data": "माझा सर्व आरोग्य डेटा हटवा",
  "Download all my health data": "माझा सर्व आरोग्य डेटा डाउनलोड करा"
 },
 "gu": {
  "Health Dashboard": "આરોગ્ય ડેશબોર્ડ",
  "Upload Medical Report": "મેડિકલ રિપોર્ટ અપલોડ કરો",
  "My Medical Reports": "મારા મેડિકલ રિપોર્ટ",
  "Health Trends": "આરોગ્ય વલણો",
  "AI Health Assistant": "AI આરોગ્ય સહાયક",
  "Family Health Profiles": "પરિવાર આરોગ્ય પ્રોફાઇલ",
  "Doctor Visit Summary": "ડૉક્ટર મુલાકાત સારાંશ",
  "Appointments": "એપોઇન્ટમેન્ટ",
  "Medicine Reminders": "દવા રિમાઇન્ડર",
  "Repeat Test Reminders": "ફરી ટેસ્ટ રિમાઇન્ડર",
  "Health Privacy Settings": "આરોગ્ય ગોપનીયતા સેટિંગ્સ",
  "Your Health, Your Understanding": "તમારું આરોગ્ય, તમારી સમજ",
  "Back to MeiKural Sabha": "મેયકુરલ સભા પર પાછા",
  "More": "વધુ",
  "Lock health records": "આરોગ્ય રેકોર્ડ લોક કરો",
  "Health PIN": "આરોગ્ય PIN",
  "Share reports": "રિપોર્ટ શેર કરો",
  "Everyone": "બધા",
  "Add reminder": "રિમાઇન્ડર ઉમેરો",
  "Panchayat health camps": "પંચાયત આરોગ્ય શિબિરો",
  "Register": "નોંધણી કરો",
  "Registered": "નોંધાયેલ",
  "Delete all my health data": "મારો બધો આરોગ્ય ડેટા કાઢી નાખો",
  "Download all my health data": "મારો બધો આરોગ્ય ડેટા ડાઉનલોડ કરો"
 },
 "pa": {
  "Health Dashboard": "ਸਿਹਤ ਡੈਸ਼ਬੋਰਡ",
  "Upload Medical Report": "ਮੈਡੀਕਲ ਰਿਪੋਰਟ ਅੱਪਲੋਡ ਕਰੋ",
  "My Medical Reports": "ਮੇਰੀਆਂ ਮੈਡੀਕਲ ਰਿਪੋਰਟਾਂ",
  "Health Trends": "ਸਿਹਤ ਰੁਝਾਨ",
  "AI Health Assistant": "AI ਸਿਹਤ ਸਹਾਇਕ",
  "Family Health Profiles": "ਪਰਿਵਾਰ ਸਿਹਤ ਪ੍ਰੋਫਾਈਲ",
  "Doctor Visit Summary": "ਡਾਕਟਰ ਮੁਲਾਕਾਤ ਸਾਰ",
  "Appointments": "ਮੁਲਾਕਾਤਾਂ",
  "Medicine Reminders": "ਦਵਾਈ ਰਿਮਾਈਂਡਰ",
  "Repeat Test Reminders": "ਦੁਬਾਰਾ ਟੈਸਟ ਰਿਮਾਈਂਡਰ",
  "Health Privacy Settings": "ਸਿਹਤ ਨਿੱਜਤਾ ਸੈਟਿੰਗਾਂ",
  "Your Health, Your Understanding": "ਤੁਹਾਡੀ ਸਿਹਤ, ਤੁਹਾਡੀ ਸਮਝ",
  "Back to MeiKural Sabha": "ਮੇਯਕੁਰਲ ਸਭਾ 'ਤੇ ਵਾਪਸ",
  "More": "ਹੋਰ",
  "Lock health records": "ਸਿਹਤ ਰਿਕਾਰਡ ਲਾਕ ਕਰੋ",
  "Health PIN": "ਸਿਹਤ PIN",
  "Share reports": "ਰਿਪੋਰਟਾਂ ਸਾਂਝੀਆਂ ਕਰੋ",
  "Everyone": "ਸਾਰੇ",
  "Add reminder": "ਰਿਮਾਈਂਡਰ ਜੋੜੋ",
  "Panchayat health camps": "ਪੰਚਾਇਤ ਸਿਹਤ ਕੈਂਪ",
  "Register": "ਰਜਿਸਟਰ ਕਰੋ",
  "Registered": "ਰਜਿਸਟਰਡ",
  "Delete all my health data": "ਮੇਰਾ ਸਾਰਾ ਸਿਹਤ ਡਾਟਾ ਮਿਟਾਓ",
  "Download all my health data": "ਮੇਰਾ ਸਾਰਾ ਸਿਹਤ ਡਾਟਾ ਡਾਊਨਲੋਡ ਕਰੋ"
 },
 "or": {
  "Health Dashboard": "ସ୍ୱାସ୍ଥ୍ୟ ଡ୍ୟାସବୋର୍ଡ",
  "Upload Medical Report": "ମେଡିକାଲ ରିପୋର୍ଟ ଅପଲୋଡ କରନ୍ତୁ",
  "My Medical Reports": "ମୋର ମେଡିକାଲ ରିପୋର୍ଟ",
  "Health Trends": "ସ୍ୱାସ୍ଥ୍ୟ ଧାରା",
  "AI Health Assistant": "AI ସ୍ୱାସ୍ଥ୍ୟ ସହାୟକ",
  "Family Health Profiles": "ପରିବାର ସ୍ୱାସ୍ଥ୍ୟ ପ୍ରୋଫାଇଲ",
  "Doctor Visit Summary": "ଡାକ୍ତର ସାକ୍ଷାତ ସାରାଂଶ",
  "Appointments": "ଆପଏଣ୍ଟମେଣ୍ଟ",
  "Medicine Reminders": "ଔଷଧ ସ୍ମାରକ",
  "Repeat Test Reminders": "ପୁନଃ ପରୀକ୍ଷା ସ୍ମାରକ",
  "Health Privacy Settings": "ସ୍ୱାସ୍ଥ୍ୟ ଗୋପନୀୟତା ସେଟିଂସ",
  "Your Health, Your Understanding": "ଆପଣଙ୍କ ସ୍ୱାସ୍ଥ୍ୟ, ଆପଣଙ୍କ ବୁଝାମଣା",
  "Back to MeiKural Sabha": "ମେୟକୁରଳ ସଭାକୁ ଫେରନ୍ତୁ",
  "More": "ଅଧିକ",
  "Lock health records": "ସ୍ୱାସ୍ଥ୍ୟ ରେକର୍ଡ ଲକ କରନ୍ତୁ",
  "Health PIN": "ସ୍ୱାସ୍ଥ୍ୟ PIN",
  "Share reports": "ରିପୋର୍ଟ ସେୟାର କରନ୍ତୁ",
  "Everyone": "ସମସ୍ତେ",
  "Add reminder": "ସ୍ମାରକ ଯୋଡନ୍ତୁ",
  "Panchayat health camps": "ପଞ୍ଚାୟତ ସ୍ୱାସ୍ଥ୍ୟ ଶିବିର",
  "Register": "ପଞ୍ଜୀକରଣ କରନ୍ତୁ",
  "Registered": "ପଞ୍ଜୀକୃତ",
  "Delete all my health data": "ମୋର ସମସ୍ତ ସ୍ୱାସ୍ଥ୍ୟ ତଥ୍ୟ ବିଲୋପ କରନ୍ତୁ",
  "Download all my health data": "ମୋର ସମସ୍ତ ସ୍ୱାସ୍ଥ୍ୟ ତଥ୍ୟ ଡାଉନଲୋଡ କରନ୍ତୁ"
 },
 "ur": {
  "Health Dashboard": "صحت ڈیش بورڈ",
  "Upload Medical Report": "میڈیکل رپورٹ اپ لوڈ کریں",
  "My Medical Reports": "میری میڈیکل رپورٹیں",
  "Health Trends": "صحت کے رجحانات",
  "AI Health Assistant": "AI صحت معاون",
  "Family Health Profiles": "خاندانی صحت پروفائل",
  "Doctor Visit Summary": "ڈاکٹر ملاقات کا خلاصہ",
  "Appointments": "اپائنٹمنٹس",
  "Medicine Reminders": "دوا کی یاد دہانیاں",
  "Repeat Test Reminders": "دوبارہ ٹیسٹ کی یاد دہانیاں",
  "Health Privacy Settings": "صحت کی رازداری کی ترتیبات",
  "Your Health, Your Understanding": "آپ کی صحت، آپ کی سمجھ",
  "Back to MeiKural Sabha": "میکورل سبھا پر واپس",
  "More": "مزید",
  "Lock health records": "صحت کے ریکارڈ لاک کریں",
  "Health PIN": "صحت PIN",
  "Share reports": "رپورٹیں شیئر کریں",
  "Everyone": "سب",
  "Add reminder": "یاد دہانی شامل کریں",
  "Panchayat health camps": "پنچایت صحت کیمپ",
  "Register": "رجسٹر کریں",
  "Registered": "رجسٹرڈ",
  "Delete all my health data": "میرا تمام صحت ڈیٹا حذف کریں",
  "Download all my health data": "میرا تمام صحت ڈیٹا ڈاؤن لوڈ کریں"
 }
};

// ------------------------------------------------------------------ Health camps → "My health reports" (Health ReportMate, in the portal)
// The medical-report functions of ReportMate, shown as a tab of the Health camps page (citizens only):
// upload a report (PDF / photo / text), plain-language explanation, family members, trends and questions.
// Backend: /api/hrm/* (backend/health_reportmate). Records are encrypted on the server and visible only to the citizen.
// Text comes from ReportMate's own translation packs (/api/hrm/pack/<lang>) plus HRM_EXTRA and HR_TX below.
const HR = { map: null, lang: null, members: [], member: null, view: "list", rid: null, chat: {}, status: null };
const HR_TX = {
  ta: { "Title (optional)": "தலைப்பு (விருப்பம்)", "Download original file": "அசல் கோப்பைப் பதிவிறக்கு", "Latest report": "சமீபத்திய அறிக்கை", "Report saved and explained.": "அறிக்கை சேமிக்கப்பட்டு விளக்கப்பட்டது.", "Enter your Health PIN to open your reports.": "உங்கள் அறிக்கைகளைத் திறக்க சுகாதார PIN-ஐ உள்ளிடவும்.", "Unlock": "திற", "Maximum file size": "அதிகபட்ச கோப்பு அளவு", "Only you can see your health reports. Panchayat officials cannot.": "உங்கள் சுகாதார அறிக்கைகளை நீங்கள் மட்டுமே பார்க்க முடியும். ஊராட்சி அலுவலர்களால் பார்க்க முடியாது." },
  hi: { "Title (optional)": "शीर्षक (वैकल्पिक)", "Download original file": "मूल फ़ाइल डाउनलोड करें", "Latest report": "नवीनतम रिपोर्ट", "Report saved and explained.": "रिपोर्ट सहेजी गई और समझाई गई।", "Enter your Health PIN to open your reports.": "अपनी रिपोर्ट खोलने के लिए स्वास्थ्य PIN डालें।", "Unlock": "खोलें", "Maximum file size": "अधिकतम फ़ाइल आकार", "Only you can see your health reports. Panchayat officials cannot.": "आपकी स्वास्थ्य रिपोर्ट केवल आप देख सकते हैं। पंचायत अधिकारी नहीं देख सकते।" },
  te: { "Title (optional)": "శీర్షిక (ఐచ్ఛికం)", "Download original file": "అసలు ఫైల్‌ను డౌన్‌లోడ్ చేయండి", "Latest report": "తాజా నివేదిక", "Report saved and explained.": "నివేదిక సేవ్ చేయబడింది, వివరించబడింది.", "Enter your Health PIN to open your reports.": "మీ నివేదికలు తెరవడానికి ఆరోగ్య PIN నమోదు చేయండి.", "Unlock": "తెరవండి", "Maximum file size": "గరిష్ఠ ఫైల్ పరిమాణం", "Only you can see your health reports. Panchayat officials cannot.": "మీ ఆరోగ్య నివేదికలను మీరు మాత్రమే చూడగలరు. పంచాయతీ అధికారులు చూడలేరు." },
  kn: { "Title (optional)": "ಶೀರ್ಷಿಕೆ (ಐಚ್ಛಿಕ)", "Download original file": "ಮೂಲ ಫೈಲ್ ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ", "Latest report": "ಇತ್ತೀಚಿನ ವರದಿ", "Report saved and explained.": "ವರದಿ ಉಳಿಸಲಾಗಿದೆ ಮತ್ತು ವಿವರಿಸಲಾಗಿದೆ.", "Enter your Health PIN to open your reports.": "ನಿಮ್ಮ ವರದಿಗಳನ್ನು ತೆರೆಯಲು ಆರೋಗ್ಯ PIN ನಮೂದಿಸಿ.", "Unlock": "ತೆರೆಯಿರಿ", "Maximum file size": "ಗರಿಷ್ಠ ಫೈಲ್ ಗಾತ್ರ", "Only you can see your health reports. Panchayat officials cannot.": "ನಿಮ್ಮ ಆರೋಗ್ಯ ವರದಿಗಳನ್ನು ನೀವು ಮಾತ್ರ ನೋಡಬಹುದು. ಪಂಚಾಯತ್ ಅಧಿಕಾರಿಗಳು ನೋಡಲಾರರು." },
  ml: { "Title (optional)": "തലക്കെട്ട് (ഐച്ഛികം)", "Download original file": "യഥാർത്ഥ ഫയൽ ഡൗൺലോഡ് ചെയ്യുക", "Latest report": "ഏറ്റവും പുതിയ റിപ്പോർട്ട്", "Report saved and explained.": "റിപ്പോർട്ട് സേവ് ചെയ്ത് വിശദീകരിച്ചു.", "Enter your Health PIN to open your reports.": "റിപ്പോർട്ടുകൾ തുറക്കാൻ ആരോഗ്യ PIN നൽകുക.", "Unlock": "തുറക്കുക", "Maximum file size": "പരമാവധി ഫയൽ വലുപ്പം", "Only you can see your health reports. Panchayat officials cannot.": "നിങ്ങളുടെ ആരോഗ്യ റിപ്പോർട്ടുകൾ നിങ്ങൾക്ക് മാത്രമേ കാണാനാകൂ. പഞ്ചായത്ത് ഉദ്യോഗസ്ഥർക്ക് കാണാനാകില്ല." },
  bn: { "Title (optional)": "শিরোনাম (ঐচ্ছিক)", "Download original file": "মূল ফাইল ডাউনলোড করুন", "Latest report": "সর্বশেষ রিপোর্ট", "Report saved and explained.": "রিপোর্ট সংরক্ষিত ও ব্যাখ্যা করা হয়েছে।", "Enter your Health PIN to open your reports.": "রিপোর্ট খুলতে আপনার স্বাস্থ্য PIN দিন।", "Unlock": "খুলুন", "Maximum file size": "সর্বোচ্চ ফাইলের আকার", "Only you can see your health reports. Panchayat officials cannot.": "আপনার স্বাস্থ্য রিপোর্ট শুধু আপনিই দেখতে পারেন। পঞ্চায়েত কর্মকর্তারা পারেন না।" },
  mr: { "Title (optional)": "शीर्षक (ऐच्छिक)", "Download original file": "मूळ फाइल डाउनलोड करा", "Latest report": "नवीनतम अहवाल", "Report saved and explained.": "अहवाल जतन केला आणि समजावला.", "Enter your Health PIN to open your reports.": "तुमचे अहवाल उघडण्यासाठी आरोग्य PIN टाका.", "Unlock": "उघडा", "Maximum file size": "कमाल फाइल आकार", "Only you can see your health reports. Panchayat officials cannot.": "तुमचे आरोग्य अहवाल फक्त तुम्हीच पाहू शकता. पंचायत अधिकारी पाहू शकत नाहीत." },
  gu: { "Title (optional)": "શીર્ષક (વૈકલ્પિક)", "Download original file": "મૂળ ફાઇલ ડાઉનલોડ કરો", "Latest report": "નવીનતમ રિપોર્ટ", "Report saved and explained.": "રિપોર્ટ સાચવ્યો અને સમજાવ્યો.", "Enter your Health PIN to open your reports.": "તમારા રિપોર્ટ ખોલવા આરોગ્ય PIN દાખલ કરો.", "Unlock": "ખોલો", "Maximum file size": "મહત્તમ ફાઇલ કદ", "Only you can see your health reports. Panchayat officials cannot.": "તમારા આરોગ્ય રિપોર્ટ ફક્ત તમે જ જોઈ શકો છો. પંચાયત અધિકારીઓ જોઈ શકતા નથી." },
  pa: { "Title (optional)": "ਸਿਰਲੇਖ (ਵਿਕਲਪਿਕ)", "Download original file": "ਮੂਲ ਫ਼ਾਈਲ ਡਾਊਨਲੋਡ ਕਰੋ", "Latest report": "ਤਾਜ਼ਾ ਰਿਪੋਰਟ", "Report saved and explained.": "ਰਿਪੋਰਟ ਸੰਭਾਲੀ ਗਈ ਅਤੇ ਸਮਝਾਈ ਗਈ।", "Enter your Health PIN to open your reports.": "ਆਪਣੀਆਂ ਰਿਪੋਰਟਾਂ ਖੋਲ੍ਹਣ ਲਈ ਸਿਹਤ PIN ਦਰਜ ਕਰੋ।", "Unlock": "ਖੋਲ੍ਹੋ", "Maximum file size": "ਵੱਧ ਤੋਂ ਵੱਧ ਫ਼ਾਈਲ ਆਕਾਰ", "Only you can see your health reports. Panchayat officials cannot.": "ਤੁਹਾਡੀਆਂ ਸਿਹਤ ਰਿਪੋਰਟਾਂ ਸਿਰਫ਼ ਤੁਸੀਂ ਦੇਖ ਸਕਦੇ ਹੋ। ਪੰਚਾਇਤ ਅਧਿਕਾਰੀ ਨਹੀਂ ਦੇਖ ਸਕਦੇ।" },
  or: { "Title (optional)": "ଶୀର୍ଷକ (ଇଚ୍ଛାଧୀନ)", "Download original file": "ମୂଳ ଫାଇଲ ଡାଉନଲୋଡ କରନ୍ତୁ", "Latest report": "ସର୍ବଶେଷ ରିପୋର୍ଟ", "Report saved and explained.": "ରିପୋର୍ଟ ସଞ୍ଚୟ ହେଲା ଓ ବୁଝାଇ ଦିଆଗଲା।", "Enter your Health PIN to open your reports.": "ଆପଣଙ୍କ ରିପୋର୍ଟ ଖୋଲିବାକୁ ସ୍ୱାସ୍ଥ୍ୟ PIN ଦିଅନ୍ତୁ।", "Unlock": "ଖୋଲନ୍ତୁ", "Maximum file size": "ସର୍ବାଧିକ ଫାଇଲ ଆକାର", "Only you can see your health reports. Panchayat officials cannot.": "ଆପଣଙ୍କ ସ୍ୱାସ୍ଥ୍ୟ ରିପୋର୍ଟ କେବଳ ଆପଣ ଦେଖିପାରିବେ। ପଞ୍ଚାୟତ ଅଧିକାରୀ ଦେଖିପାରିବେ ନାହିଁ।" },
  ur: { "Title (optional)": "عنوان (اختیاری)", "Download original file": "اصل فائل ڈاؤن لوڈ کریں", "Latest report": "تازہ ترین رپورٹ", "Report saved and explained.": "رپورٹ محفوظ ہوگئی اور سمجھا دی گئی۔", "Enter your Health PIN to open your reports.": "اپنی رپورٹیں کھولنے کے لیے صحت PIN درج کریں۔", "Unlock": "کھولیں", "Maximum file size": "فائل کا زیادہ سے زیادہ سائز", "Only you can see your health reports. Panchayat officials cannot.": "آپ کی صحت کی رپورٹیں صرف آپ دیکھ سکتے ہیں۔ پنچایت افسران نہیں دیکھ سکتے۔" },
};
// Photo upload labels (Dec 2026)
for (const [l, m] of Object.entries({"ta": {"Choose photos or PDF": "புகைப்படங்கள் அல்லது PDF தேர்வுசெய்", "Remove": "நீக்கு", "Up to {0} photos or files per report.": "ஒரு அறிக்கைக்கு அதிகபட்சம் {0} புகைப்படங்கள் அல்லது கோப்புகள்.", "Camera not available. Choose a photo instead.": "கேமரா கிடைக்கவில்லை. புகைப்படத்தைத் தேர்வுசெய்யவும்.", "Capture": "படம் எடு", "Done": "முடிந்தது", "Reading photo {0} of {1}…": "புகைப்படம் {0} / {1} படிக்கப்படுகிறது…", "Photo reading isn't available in this browser. The photos will still be saved.": "இந்த உலாவியில் புகைப்படங்களைப் படிக்க முடியவில்லை. புகைப்படங்கள் சேமிக்கப்படும்.", "Uploading {0} of {1}…": "{0} / {1} பதிவேற்றப்படுகிறது…", "Photos and files": "புகைப்படங்கள் மற்றும் கோப்புகள்", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "புகைப்படங்கள் இந்தச் சாதனத்திலேயே படிக்கப்படுகின்றன. பொத்தானை அழுத்தும் வரை எதுவும் அனுப்பப்படாது.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "புகைப்படங்கள் சேமிக்கப்பட்டன, ஆனால் அவற்றிலிருந்து பரிசோதனை மதிப்புகளைப் படிக்க முடியவில்லை. மதிப்புகளை உரைப் பெட்டியில் தட்டச்சு செய்யவும், தெளிவான புகைப்படம் சேர்க்கவும், அல்லது ஆய்வகத்தின் PDF-ஐப் பதிவேற்றவும்.", "No photos or files yet.": "இன்னும் புகைப்படங்கள் அல்லது கோப்புகள் இல்லை.", "Add photos": "புகைப்படங்கள் சேர்", "Save photos": "புகைப்படங்களைச் சேமி", "Remove this photo?": "இந்தப் புகைப்படத்தை நீக்கவா?", "Removed.": "நீக்கப்பட்டது.", "Photos added. The report was explained again.": "புகைப்படங்கள் சேர்க்கப்பட்டன. அறிக்கை மீண்டும் விளக்கப்பட்டது.", "Photos added.": "புகைப்படங்கள் சேர்க்கப்பட்டன."}, "hi": {"Choose photos or PDF": "फ़ोटो या PDF चुनें", "Remove": "हटाएँ", "Up to {0} photos or files per report.": "एक रिपोर्ट में अधिकतम {0} फ़ोटो या फ़ाइलें।", "Camera not available. Choose a photo instead.": "कैमरा उपलब्ध नहीं है। कोई फ़ोटो चुनें।", "Capture": "फ़ोटो लें", "Done": "हो गया", "Reading photo {0} of {1}…": "फ़ोटो {0} / {1} पढ़ी जा रही है…", "Photo reading isn't available in this browser. The photos will still be saved.": "इस ब्राउज़र में फ़ोटो पढ़ना संभव नहीं है। फ़ोटो फिर भी सहेजी जाएँगी।", "Uploading {0} of {1}…": "{0} / {1} अपलोड हो रहा है…", "Photos and files": "फ़ोटो और फ़ाइलें", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "फ़ोटो इसी डिवाइस पर पढ़ी जाती हैं। बटन दबाने तक कुछ भी नहीं भेजा जाता।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "फ़ोटो सहेज ली गईं, लेकिन उनसे जाँच के मान नहीं पढ़े जा सके। मान टेक्स्ट बॉक्स में लिखें, साफ़ फ़ोटो जोड़ें, या लैब की PDF अपलोड करें।", "No photos or files yet.": "अभी कोई फ़ोटो या फ़ाइल नहीं।", "Add photos": "फ़ोटो जोड़ें", "Save photos": "फ़ोटो सहेजें", "Remove this photo?": "यह फ़ोटो हटाएँ?", "Removed.": "हटा दिया गया।", "Photos added. The report was explained again.": "फ़ोटो जोड़ी गईं। रिपोर्ट फिर से समझाई गई।", "Photos added.": "फ़ोटो जोड़ी गईं।"}, "te": {"Choose photos or PDF": "ఫోటోలు లేదా PDF ఎంచుకోండి", "Remove": "తీసివేయండి", "Up to {0} photos or files per report.": "ఒక నివేదికకు గరిష్ఠంగా {0} ఫోటోలు లేదా ఫైళ్లు.", "Camera not available. Choose a photo instead.": "కెమెరా అందుబాటులో లేదు. ఫోటోను ఎంచుకోండి.", "Capture": "ఫోటో తీయండి", "Done": "పూర్తయింది", "Reading photo {0} of {1}…": "ఫోటో {0} / {1} చదువుతోంది…", "Photo reading isn't available in this browser. The photos will still be saved.": "ఈ బ్రౌజర్‌లో ఫోటోలు చదవడం సాధ్యం కాదు. ఫోటోలు మాత్రం సేవ్ అవుతాయి.", "Uploading {0} of {1}…": "{0} / {1} అప్‌లోడ్ అవుతోంది…", "Photos and files": "ఫోటోలు మరియు ఫైళ్లు", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ఫోటోలు ఈ పరికరంలోనే చదవబడతాయి. బటన్ నొక్కే వరకు ఏదీ పంపబడదు.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ఫోటోలు సేవ్ అయ్యాయి, కానీ వాటి నుండి పరీక్ష విలువలు చదవలేకపోయాం. విలువలను టెక్స్ట్ బాక్స్‌లో టైప్ చేయండి, స్పష్టమైన ఫోటో జోడించండి, లేదా ల్యాబ్ PDF అప్‌లోడ్ చేయండి.", "No photos or files yet.": "ఇంకా ఫోటోలు లేదా ఫైళ్లు లేవు.", "Add photos": "ఫోటోలు జోడించండి", "Save photos": "ఫోటోలు సేవ్ చేయండి", "Remove this photo?": "ఈ ఫోటోను తీసివేయాలా?", "Removed.": "తీసివేయబడింది.", "Photos added. The report was explained again.": "ఫోటోలు జోడించబడ్డాయి. నివేదిక మళ్లీ వివరించబడింది.", "Photos added.": "ఫోటోలు జోడించబడ్డాయి."}, "kn": {"Choose photos or PDF": "ಫೋಟೋಗಳು ಅಥವಾ PDF ಆಯ್ಕೆಮಾಡಿ", "Remove": "ತೆಗೆದುಹಾಕಿ", "Up to {0} photos or files per report.": "ಒಂದು ವರದಿಗೆ ಗರಿಷ್ಠ {0} ಫೋಟೋಗಳು ಅಥವಾ ಫೈಲ್‌ಗಳು.", "Camera not available. Choose a photo instead.": "ಕ್ಯಾಮೆರಾ ಲಭ್ಯವಿಲ್ಲ. ಫೋಟೋ ಆಯ್ಕೆಮಾಡಿ.", "Capture": "ಫೋಟೋ ತೆಗೆಯಿರಿ", "Done": "ಮುಗಿದಿದೆ", "Reading photo {0} of {1}…": "ಫೋಟೋ {0} / {1} ಓದಲಾಗುತ್ತಿದೆ…", "Photo reading isn't available in this browser. The photos will still be saved.": "ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಫೋಟೋ ಓದಲು ಸಾಧ್ಯವಿಲ್ಲ. ಫೋಟೋಗಳನ್ನು ಉಳಿಸಲಾಗುತ್ತದೆ.", "Uploading {0} of {1}…": "{0} / {1} ಅಪ್‌ಲೋಡ್ ಆಗುತ್ತಿದೆ…", "Photos and files": "ಫೋಟೋಗಳು ಮತ್ತು ಫೈಲ್‌ಗಳು", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ಫೋಟೋಗಳನ್ನು ಈ ಸಾಧನದಲ್ಲೇ ಓದಲಾಗುತ್ತದೆ. ಬಟನ್ ಒತ್ತುವವರೆಗೆ ಏನನ್ನೂ ಕಳುಹಿಸಲಾಗುವುದಿಲ್ಲ.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ಫೋಟೋಗಳನ್ನು ಉಳಿಸಲಾಗಿದೆ, ಆದರೆ ಅವುಗಳಿಂದ ಪರೀಕ್ಷಾ ಮೌಲ್ಯಗಳನ್ನು ಓದಲಾಗಲಿಲ್ಲ. ಮೌಲ್ಯಗಳನ್ನು ಪಠ್ಯ ಪೆಟ್ಟಿಗೆಯಲ್ಲಿ ಟೈಪ್ ಮಾಡಿ, ಸ್ಪಷ್ಟ ಫೋಟೋ ಸೇರಿಸಿ ಅಥವಾ ಲ್ಯಾಬ್ PDF ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.", "No photos or files yet.": "ಇನ್ನೂ ಫೋಟೋಗಳು ಅಥವಾ ಫೈಲ್‌ಗಳಿಲ್ಲ.", "Add photos": "ಫೋಟೋಗಳನ್ನು ಸೇರಿಸಿ", "Save photos": "ಫೋಟೋಗಳನ್ನು ಉಳಿಸಿ", "Remove this photo?": "ಈ ಫೋಟೋ ತೆಗೆದುಹಾಕಬೇಕೇ?", "Removed.": "ತೆಗೆದುಹಾಕಲಾಗಿದೆ.", "Photos added. The report was explained again.": "ಫೋಟೋಗಳನ್ನು ಸೇರಿಸಲಾಗಿದೆ. ವರದಿಯನ್ನು ಮತ್ತೆ ವಿವರಿಸಲಾಗಿದೆ.", "Photos added.": "ಫೋಟೋಗಳನ್ನು ಸೇರಿಸಲಾಗಿದೆ."}, "ml": {"Choose photos or PDF": "ഫോട്ടോകൾ അല്ലെങ്കിൽ PDF തിരഞ്ഞെടുക്കുക", "Remove": "നീക്കം ചെയ്യുക", "Up to {0} photos or files per report.": "ഒരു റിപ്പോർട്ടിന് പരമാവധി {0} ഫോട്ടോകൾ അല്ലെങ്കിൽ ഫയലുകൾ.", "Camera not available. Choose a photo instead.": "ക്യാമറ ലഭ്യമല്ല. ഒരു ഫോട്ടോ തിരഞ്ഞെടുക്കുക.", "Capture": "ഫോട്ടോ എടുക്കുക", "Done": "കഴിഞ്ഞു", "Reading photo {0} of {1}…": "ഫോട്ടോ {0} / {1} വായിക്കുന്നു…", "Photo reading isn't available in this browser. The photos will still be saved.": "ഈ ബ്രൗസറിൽ ഫോട്ടോ വായിക്കാൻ കഴിയില്ല. ഫോട്ടോകൾ സേവ് ചെയ്യും.", "Uploading {0} of {1}…": "{0} / {1} അപ്‌ലോഡ് ചെയ്യുന്നു…", "Photos and files": "ഫോട്ടോകളും ഫയലുകളും", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ഫോട്ടോകൾ ഈ ഉപകരണത്തിൽ തന്നെ വായിക്കുന്നു. ബട്ടൺ അമർത്തുന്നതുവരെ ഒന്നും അയയ്ക്കില്ല.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ഫോട്ടോകൾ സേവ് ചെയ്തു, പക്ഷേ അവയിൽ നിന്ന് പരിശോധനാ മൂല്യങ്ങൾ വായിക്കാനായില്ല. മൂല്യങ്ങൾ ടെക്സ്റ്റ് ബോക്സിൽ ടൈപ്പ് ചെയ്യുക, വ്യക്തമായ ഫോട്ടോ ചേർക്കുക, അല്ലെങ്കിൽ ലാബിന്റെ PDF അപ്‌ലോഡ് ചെയ്യുക.", "No photos or files yet.": "ഇതുവരെ ഫോട്ടോകളോ ഫയലുകളോ ഇല്ല.", "Add photos": "ഫോട്ടോകൾ ചേർക്കുക", "Save photos": "ഫോട്ടോകൾ സേവ് ചെയ്യുക", "Remove this photo?": "ഈ ഫോട്ടോ നീക്കം ചെയ്യണോ?", "Removed.": "നീക്കം ചെയ്തു.", "Photos added. The report was explained again.": "ഫോട്ടോകൾ ചേർത്തു. റിപ്പോർട്ട് വീണ്ടും വിശദീകരിച്ചു.", "Photos added.": "ഫോട്ടോകൾ ചേർത്തു."}, "bn": {"Choose photos or PDF": "ছবি বা PDF বেছে নিন", "Remove": "সরান", "Up to {0} photos or files per report.": "একটি রিপোর্টে সর্বোচ্চ {0}টি ছবি বা ফাইল।", "Camera not available. Choose a photo instead.": "ক্যামেরা পাওয়া যাচ্ছে না। একটি ছবি বেছে নিন।", "Capture": "ছবি তুলুন", "Done": "হয়ে গেছে", "Reading photo {0} of {1}…": "ছবি {0} / {1} পড়া হচ্ছে…", "Photo reading isn't available in this browser. The photos will still be saved.": "এই ব্রাউজারে ছবি পড়া যাচ্ছে না। ছবিগুলি তবুও সংরক্ষিত হবে।", "Uploading {0} of {1}…": "{0} / {1} আপলোড হচ্ছে…", "Photos and files": "ছবি ও ফাইল", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ছবিগুলি এই ডিভাইসেই পড়া হয়। বোতাম না চাপা পর্যন্ত কিছুই পাঠানো হয় না।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ছবিগুলি সংরক্ষিত হয়েছে, কিন্তু সেগুলি থেকে পরীক্ষার মান পড়া যায়নি। মানগুলি টেক্সট বক্সে লিখুন, পরিষ্কার ছবি যোগ করুন, বা ল্যাবের PDF আপলোড করুন।", "No photos or files yet.": "এখনও কোনো ছবি বা ফাইল নেই।", "Add photos": "ছবি যোগ করুন", "Save photos": "ছবি সংরক্ষণ করুন", "Remove this photo?": "এই ছবিটি সরাবেন?", "Removed.": "সরানো হয়েছে।", "Photos added. The report was explained again.": "ছবি যোগ হয়েছে। রিপোর্ট আবার ব্যাখ্যা করা হয়েছে।", "Photos added.": "ছবি যোগ হয়েছে।"}, "mr": {"Choose photos or PDF": "फोटो किंवा PDF निवडा", "Remove": "काढा", "Up to {0} photos or files per report.": "एका अहवालासाठी जास्तीत जास्त {0} फोटो किंवा फाइल्स.", "Camera not available. Choose a photo instead.": "कॅमेरा उपलब्ध नाही. फोटो निवडा.", "Capture": "फोटो घ्या", "Done": "झाले", "Reading photo {0} of {1}…": "फोटो {0} / {1} वाचत आहे…", "Photo reading isn't available in this browser. The photos will still be saved.": "या ब्राउझरमध्ये फोटो वाचता येत नाहीत. फोटो तरीही जतन होतील.", "Uploading {0} of {1}…": "{0} / {1} अपलोड होत आहे…", "Photos and files": "फोटो आणि फाइल्स", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "फोटो याच डिव्हाइसवर वाचले जातात. बटण दाबेपर्यंत काहीही पाठवले जात नाही.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "फोटो जतन झाले, पण त्यातून तपासणीची मूल्ये वाचता आली नाहीत. मूल्ये मजकूर पेटीत टाइप करा, स्पष्ट फोटो जोडा किंवा लॅबची PDF अपलोड करा.", "No photos or files yet.": "अजून फोटो किंवा फाइल्स नाहीत.", "Add photos": "फोटो जोडा", "Save photos": "फोटो जतन करा", "Remove this photo?": "हा फोटो काढायचा?", "Removed.": "काढले.", "Photos added. The report was explained again.": "फोटो जोडले. अहवाल पुन्हा समजावला.", "Photos added.": "फोटो जोडले."}, "gu": {"Choose photos or PDF": "ફોટા અથવા PDF પસંદ કરો", "Remove": "દૂર કરો", "Up to {0} photos or files per report.": "એક રિપોર્ટમાં વધુમાં વધુ {0} ફોટા અથવા ફાઇલો.", "Camera not available. Choose a photo instead.": "કૅમેરા ઉપલબ્ધ નથી. ફોટો પસંદ કરો.", "Capture": "ફોટો લો", "Done": "થઈ ગયું", "Reading photo {0} of {1}…": "ફોટો {0} / {1} વાંચી રહ્યા છીએ…", "Photo reading isn't available in this browser. The photos will still be saved.": "આ બ્રાઉઝરમાં ફોટા વાંચી શકાતા નથી. ફોટા તો પણ સાચવાશે.", "Uploading {0} of {1}…": "{0} / {1} અપલોડ થઈ રહ્યું છે…", "Photos and files": "ફોટા અને ફાઇલો", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ફોટા આ જ ઉપકરણ પર વાંચવામાં આવે છે. બટન દબાવો ત્યાં સુધી કંઈ મોકલાતું નથી.", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ફોટા સાચવ્યા, પરંતુ તેમાંથી તપાસનાં મૂલ્યો વાંચી શકાયાં નહીં. મૂલ્યો ટેક્સ્ટ બૉક્સમાં લખો, સ્પષ્ટ ફોટો ઉમેરો અથવા લૅબની PDF અપલોડ કરો.", "No photos or files yet.": "હજુ કોઈ ફોટા કે ફાઇલો નથી.", "Add photos": "ફોટા ઉમેરો", "Save photos": "ફોટા સાચવો", "Remove this photo?": "આ ફોટો દૂર કરવો છે?", "Removed.": "દૂર કર્યું.", "Photos added. The report was explained again.": "ફોટા ઉમેર્યા. રિપોર્ટ ફરી સમજાવ્યો.", "Photos added.": "ફોટા ઉમેર્યા."}, "pa": {"Choose photos or PDF": "ਫ਼ੋਟੋਆਂ ਜਾਂ PDF ਚੁਣੋ", "Remove": "ਹਟਾਓ", "Up to {0} photos or files per report.": "ਇੱਕ ਰਿਪੋਰਟ ਵਿੱਚ ਵੱਧ ਤੋਂ ਵੱਧ {0} ਫ਼ੋਟੋਆਂ ਜਾਂ ਫ਼ਾਈਲਾਂ।", "Camera not available. Choose a photo instead.": "ਕੈਮਰਾ ਉਪਲਬਧ ਨਹੀਂ। ਕੋਈ ਫ਼ੋਟੋ ਚੁਣੋ।", "Capture": "ਫ਼ੋਟੋ ਖਿੱਚੋ", "Done": "ਹੋ ਗਿਆ", "Reading photo {0} of {1}…": "ਫ਼ੋਟੋ {0} / {1} ਪੜ੍ਹੀ ਜਾ ਰਹੀ ਹੈ…", "Photo reading isn't available in this browser. The photos will still be saved.": "ਇਸ ਬ੍ਰਾਊਜ਼ਰ ਵਿੱਚ ਫ਼ੋਟੋ ਪੜ੍ਹਨਾ ਸੰਭਵ ਨਹੀਂ। ਫ਼ੋਟੋਆਂ ਫਿਰ ਵੀ ਸੰਭਾਲੀਆਂ ਜਾਣਗੀਆਂ।", "Uploading {0} of {1}…": "{0} / {1} ਅੱਪਲੋਡ ਹੋ ਰਿਹਾ ਹੈ…", "Photos and files": "ਫ਼ੋਟੋਆਂ ਅਤੇ ਫ਼ਾਈਲਾਂ", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ਫ਼ੋਟੋਆਂ ਇਸੇ ਡਿਵਾਈਸ 'ਤੇ ਪੜ੍ਹੀਆਂ ਜਾਂਦੀਆਂ ਹਨ। ਬਟਨ ਦਬਾਉਣ ਤੱਕ ਕੁਝ ਵੀ ਨਹੀਂ ਭੇਜਿਆ ਜਾਂਦਾ।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ਫ਼ੋਟੋਆਂ ਸੰਭਾਲ ਲਈਆਂ ਗਈਆਂ, ਪਰ ਉਹਨਾਂ ਤੋਂ ਜਾਂਚ ਦੇ ਮੁੱਲ ਨਹੀਂ ਪੜ੍ਹੇ ਜਾ ਸਕੇ। ਮੁੱਲ ਟੈਕਸਟ ਬਾਕਸ ਵਿੱਚ ਲਿਖੋ, ਸਾਫ਼ ਫ਼ੋਟੋ ਜੋੜੋ ਜਾਂ ਲੈਬ ਦੀ PDF ਅੱਪਲੋਡ ਕਰੋ।", "No photos or files yet.": "ਅਜੇ ਕੋਈ ਫ਼ੋਟੋ ਜਾਂ ਫ਼ਾਈਲ ਨਹੀਂ।", "Add photos": "ਫ਼ੋਟੋਆਂ ਜੋੜੋ", "Save photos": "ਫ਼ੋਟੋਆਂ ਸੰਭਾਲੋ", "Remove this photo?": "ਕੀ ਇਹ ਫ਼ੋਟੋ ਹਟਾਉਣੀ ਹੈ?", "Removed.": "ਹਟਾ ਦਿੱਤਾ।", "Photos added. The report was explained again.": "ਫ਼ੋਟੋਆਂ ਜੋੜੀਆਂ ਗਈਆਂ। ਰਿਪੋਰਟ ਦੁਬਾਰਾ ਸਮਝਾਈ ਗਈ।", "Photos added.": "ਫ਼ੋਟੋਆਂ ਜੋੜੀਆਂ ਗਈਆਂ।"}, "or": {"Choose photos or PDF": "ଫଟୋ କିମ୍ବା PDF ବାଛନ୍ତୁ", "Remove": "ହଟାନ୍ତୁ", "Up to {0} photos or files per report.": "ଗୋଟିଏ ରିପୋର୍ଟରେ ସର୍ବାଧିକ {0}ଟି ଫଟୋ କିମ୍ବା ଫାଇଲ।", "Camera not available. Choose a photo instead.": "କ୍ୟାମେରା ଉପଲବ୍ଧ ନାହିଁ। ଏକ ଫଟୋ ବାଛନ୍ତୁ।", "Capture": "ଫଟୋ ଉଠାନ୍ତୁ", "Done": "ହୋଇଗଲା", "Reading photo {0} of {1}…": "ଫଟୋ {0} / {1} ପଢ଼ାଯାଉଛି…", "Photo reading isn't available in this browser. The photos will still be saved.": "ଏହି ବ୍ରାଉଜରରେ ଫଟୋ ପଢ଼ିହେବ ନାହିଁ। ଫଟୋଗୁଡ଼ିକ ତଥାପି ସଞ୍ଚୟ ହେବ।", "Uploading {0} of {1}…": "{0} / {1} ଅପଲୋଡ ହେଉଛି…", "Photos and files": "ଫଟୋ ଓ ଫାଇଲ", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "ଫଟୋଗୁଡ଼ିକ ଏହି ଡିଭାଇସରେ ହିଁ ପଢ଼ାଯାଏ। ବଟନ ଦବାଇବା ପର୍ଯ୍ୟନ୍ତ କିଛି ପଠାଯାଏ ନାହିଁ।", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "ଫଟୋଗୁଡ଼ିକ ସଞ୍ଚୟ ହେଲା, କିନ୍ତୁ ସେଥିରୁ ପରୀକ୍ଷା ମୂଲ୍ୟ ପଢ଼ିହେଲା ନାହିଁ। ମୂଲ୍ୟଗୁଡ଼ିକ ଟେକ୍ସଟ ବକ୍ସରେ ଲେଖନ୍ତୁ, ସ୍ପଷ୍ଟ ଫଟୋ ଯୋଡ଼ନ୍ତୁ କିମ୍ବା ଲ୍ୟାବର PDF ଅପଲୋଡ କରନ୍ତୁ।", "No photos or files yet.": "ଏପର୍ଯ୍ୟନ୍ତ କୌଣସି ଫଟୋ କିମ୍ବା ଫାଇଲ ନାହିଁ।", "Add photos": "ଫଟୋ ଯୋଡ଼ନ୍ତୁ", "Save photos": "ଫଟୋ ସଞ୍ଚୟ କରନ୍ତୁ", "Remove this photo?": "ଏହି ଫଟୋ ହଟାଇବେ କି?", "Removed.": "ହଟାଗଲା।", "Photos added. The report was explained again.": "ଫଟୋ ଯୋଡ଼ାଗଲା। ରିପୋର୍ଟ ପୁଣି ବୁଝାଇ ଦିଆଗଲା।", "Photos added.": "ଫଟୋ ଯୋଡ଼ାଗଲା।"}, "ur": {"Choose photos or PDF": "تصاویر یا PDF منتخب کریں", "Remove": "ہٹائیں", "Up to {0} photos or files per report.": "ایک رپورٹ میں زیادہ سے زیادہ {0} تصاویر یا فائلیں۔", "Camera not available. Choose a photo instead.": "کیمرہ دستیاب نہیں۔ کوئی تصویر منتخب کریں۔", "Capture": "تصویر لیں", "Done": "ہو گیا", "Reading photo {0} of {1}…": "تصویر {0} / {1} پڑھی جا رہی ہے…", "Photo reading isn't available in this browser. The photos will still be saved.": "اس براؤزر میں تصاویر پڑھنا ممکن نہیں۔ تصاویر پھر بھی محفوظ ہو جائیں گی۔", "Uploading {0} of {1}…": "{0} / {1} اپ لوڈ ہو رہا ہے…", "Photos and files": "تصاویر اور فائلیں", "Photos are read on this device. Nothing is sent anywhere until you press the button.": "تصاویر اسی آلے پر پڑھی جاتی ہیں۔ بٹن دبانے تک کچھ نہیں بھیجا جاتا۔", "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF.": "تصاویر محفوظ ہو گئیں، لیکن ان سے ٹیسٹ کی قدریں نہیں پڑھی جا سکیں۔ قدریں ٹیکسٹ باکس میں لکھیں، صاف تصویر شامل کریں، یا لیب کی PDF اپ لوڈ کریں۔", "No photos or files yet.": "ابھی کوئی تصویر یا فائل نہیں۔", "Add photos": "تصاویر شامل کریں", "Save photos": "تصاویر محفوظ کریں", "Remove this photo?": "یہ تصویر ہٹائیں؟", "Removed.": "ہٹا دیا گیا۔", "Photos added. The report was explained again.": "تصاویر شامل ہو گئیں۔ رپورٹ دوبارہ سمجھائی گئی۔", "Photos added.": "تصاویر شامل ہو گئیں۔"}})) HR_TX[l] = Object.assign(HR_TX[l] || {}, m);
// Reminders, report comparison, family and camp labels (Dec 2026)
for (const [l, m] of Object.entries({"ta": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "இரத்தப் பரிசோதனை, ஸ்கேன் அல்லது எக்ஸ்-ரே அறிக்கையைச் சேர்க்கவும். உரையை ஒட்டலாம், ஆய்வகத்தின் PDF-ஐப் பதிவேற்றலாம், அல்லது புகைப்படம் எடுக்கலாம்.", "Add another time": "மற்றொரு நேரம் சேர்", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "ஒவ்வொருவரின் நினைவூட்டல்களும் செல்ல வேண்டிய எண்ணைச் சேர்க்கவும். உங்கள் எண்ணைக் காலியாக விட்டால், உங்கள் MeiKural Sabha மொபைல் எண் பயன்படுத்தப்படும்.", "Age and gender set the right normal ranges when a report does not print them.": "அறிக்கையில் சாதாரண அளவுகள் அச்சிடப்படாதபோது, வயதும் பாலினமும் சரியான அளவுகளைத் தீர்மானிக்கின்றன.", "Appointment reminders": "சந்திப்பு நினைவூட்டல்கள்", "Appointment saved": "சந்திப்பு சேமிக்கப்பட்டது", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "அடுத்த முகாம் தேதியை உங்கள் ஆரம்ப சுகாதார நிலையத்தில் அல்லது கிராம சுகாதார செவிலியரிடம் கேளுங்கள், அல்லது இலவச சுகாதார உதவி எண் 104-ஐ அழையுங்கள்.", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "இந்தத் தளத்தில் தானியங்கி WhatsApp/SMS அனுப்புதல் இன்னும் இயக்கப்படவில்லை. தளம் திறந்திருக்கும்போது நினைவூட்டல்கள் திரையில் தோன்றும், நாட்காட்டி உங்கள் தொலைபேசியில் அலாரம் அமைக்கும். WhatsApp அல்லது SMS பொத்தான்கள் மூலம் எந்த நினைவூட்டலையும் நீங்களே அனுப்பலாம்.", "Calendar": "நாட்காட்டி", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "ஒவ்வொரு கிராமத்துக்குமான முகாம் தேதிகள் இணையத்தில் வெளியிடப்படுவதில்லை. உங்கள் ஊராட்சி அல்லது சுகாதார நிலையம் அறிவிக்கும் முகாம்கள் மேலே தோன்றும்.", "Change": "மாற்றம்", "Compare reports": "அறிக்கைகளை ஒப்பிடு", "Delete this reminder?": "இந்த நினைவூட்டலை நீக்கவா?", "Deleted.": "நீக்கப்பட்டது.", "Earlier report": "முந்தைய அறிக்கை", "Edit": "திருத்து", "Edit family": "குடும்பத்தைத் திருத்து", "Enter an age between 0 and 120.": "0 முதல் 120 வரையிலான வயதை உள்ளிடவும்.", "Family member removed.": "குடும்ப உறுப்பினர் நீக்கப்பட்டார்.", "For how many days": "எத்தனை நாட்களுக்கு", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "தமிழ்நாடு சுகாதாரத் துறை கிராமப்புறங்களில் நடத்தும் இலவச நோய்த்தடுப்பு மருத்துவ முகாம்கள்: இரத்த அழுத்தம், சர்க்கரை மற்றும் பிற பொதுவான நோய்களுக்கான பரிசோதனை, தேவைப்பட்டால் மருத்துவமனைக்குப் பரிந்துரை.", "Health reminder": "சுகாதார நினைவூட்டல்", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "சுகாதாரப் பணியாளர்கள் வீடுகளுக்கு வந்து இரத்த அழுத்தம், நீரிழிவு நோய்க்குப் பரிசோதித்து மருந்துகள் வழங்குகிறார்கள்; பயணிக்க முடியாதவர்களுக்கு நோய்த்தணிப்புப் பராமரிப்பும் இயன்முறை சிகிச்சையும் அளிக்கிறார்கள்.", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "மருத்துவர் சந்திப்புகளைக் கண்காணிக்கவும். 1 நாள் மற்றும் 2 மணி நேரம் முன்பு நினைவூட்டல்கள் வரும்.", "Later report": "பிந்தைய அறிக்கை", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS நினைவூட்டல்களுக்கான மொபைல் எண் (விருப்பத்தேர்வு)", "Next:": "அடுத்து:", "No medicine reminders yet. Add one with the button above.": "இன்னும் மருந்து நினைவூட்டல்கள் இல்லை. மேலே உள்ள பொத்தான் மூலம் ஒன்றைச் சேர்க்கவும்.", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "வரவிருக்கும் சந்திப்புகள் இல்லை. இங்கே பதிவு செய்யுங்கள், அல்லது எந்த அறிக்கையிலும் நிபுணர் அருகே உள்ள பதிவு பொத்தானைத் தட்டுங்கள்.", "Notifications are on for this device.": "இந்தச் சாதனத்தில் அறிவிப்புகள் இயக்கத்தில் உள்ளன.", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "எண்கள் மறைகுறியாக்கப்பட்டுச் சேமிக்கப்படுகின்றன. செய்திகள் நினைவூட்டல் எதற்கு, எப்போது என்பதை மட்டுமே சொல்லும்; பரிசோதனை முடிவுகளை ஒருபோதும் சொல்லாது.", "Official health camp programmes in Tamil Nadu": "தமிழ்நாட்டின் அதிகாரப்பூர்வ மருத்துவ முகாம் திட்டங்கள்", "Past and cancelled visits": "கடந்த மற்றும் ரத்து செய்யப்பட்ட சந்திப்புகள்", "Paste the report text, or upload the report as a PDF or photo.": "அறிக்கையின் உரையை ஒட்டவும், அல்லது அறிக்கையை PDF அல்லது புகைப்படமாகப் பதிவேற்றவும்.", "Phone": "தொலைபேசி", "Recently sent": "சமீபத்தில் அனுப்பப்பட்டவை", "Reminder deleted.": "நினைவூட்டல் நீக்கப்பட்டது.", "Reminder set for": "நினைவூட்டல் அமைக்கப்பட்டது:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "மருத்துவர் பரிந்துரைத்த நேரத்தில் மருந்து எடுக்க நினைவூட்டல்கள். Health ReportMate ஒருபோதும் மருந்துகளையோ அளவுகளையோ பரிந்துரைக்காது.", "Remove {0} and all their reports and reminders?": "{0} மற்றும் அவர்களின் அனைத்து அறிக்கைகளையும் நினைவூட்டல்களையும் நீக்கவா?", "Same as {0} on {1}": "{1} அன்று இருந்த {0} போலவே", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "தமிழ்நாடு முழுவதும் நிபுணர் மருத்துவர்களின் இலவச பரிசோதனைகள் மற்றும் ஆலோசனைகளுடன் கூடிய சிறப்பு மருத்துவ முகாம்கள்.", "Test sent. Check the phone.": "சோதனைச் செய்தி அனுப்பப்பட்டது. தொலைபேசியைப் பாருங்கள்.", "The file is too large. Take a photo instead, or upload a smaller PDF.": "கோப்பு மிகப் பெரியது. அதற்குப் பதிலாகப் புகைப்படம் எடுக்கவும், அல்லது சிறிய PDF-ஐப் பதிவேற்றவும்.", "Trend": "போக்கு", "Turn on notifications": "அறிவிப்புகளை இயக்கு", "Until I delete it": "நான் நீக்கும் வரை", "Upload failed. Check the internet connection and try again.": "பதிவேற்றம் தோல்வியடைந்தது. இணைய இணைப்பைச் சரிபார்த்து மீண்டும் முயலவும்.", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "ஆய்வகத்தின் PDF-ஐப் பதிவேற்றவும், அறிக்கையைப் புகைப்படம் எடுக்கவும், அல்லது அறிக்கையின் உரையை நகலெடுத்து கீழே ஒட்டவும். அறிக்கை உள்ளமைந்த மருத்துவ மொழி விதிகளால் பகுப்பாய்வு செய்யப்பட்டு மறைகுறியாக்கிச் சேமிக்கப்படுகிறது.", "around": "சுமார்", "e.g. after breakfast": "எ.கா. காலை உணவுக்குப் பிறகு", "reports": "அறிக்கைகள்", "{0} days": "{0} நாட்கள்", "Better": "முன்னேற்றம்", "Worse": "மோசமடைந்தது", "Same": "மாற்றமில்லை", "Still normal": "இன்னும் சாதாரணம்", "Up from {0} on {1}": "{1} அன்று இருந்த {0}-லிருந்து உயர்வு", "Down from {0} on {1}": "{1} அன்று இருந்த {0}-லிருந்து குறைவு", "Edit family member": "குடும்ப உறுப்பினரைத் திருத்து", "Saved.": "சேமிக்கப்பட்டது.", "Family member added.": "குடும்ப உறுப்பினர் சேர்க்கப்பட்டார்.", "Add": "சேர்"}, "hi": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "ब्लड टेस्ट, स्कैन या एक्स-रे रिपोर्ट जोड़ें। आप टेक्स्ट चिपका सकते हैं, लैब की PDF अपलोड कर सकते हैं, या फ़ोटो ले सकते हैं।", "Add another time": "एक और समय जोड़ें", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "हर व्यक्ति के रिमाइंडर जिस नंबर पर जाने चाहिए, वह जोड़ें। अपना नंबर खाली छोड़ने पर आपका MeiKural Sabha मोबाइल नंबर इस्तेमाल होगा।", "Age and gender set the right normal ranges when a report does not print them.": "जब रिपोर्ट में सामान्य सीमा छपी न हो, तब उम्र और लिंग से सही सीमा तय होती है।", "Appointment reminders": "अपॉइंटमेंट रिमाइंडर", "Appointment saved": "अपॉइंटमेंट सहेजा गया", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "अगले कैंप की तारीख़ अपने प्राथमिक स्वास्थ्य केंद्र या ग्राम स्वास्थ्य नर्स से पूछें, या मुफ़्त स्वास्थ्य हेल्पलाइन 104 पर कॉल करें।", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "इस पोर्टल पर अपने-आप WhatsApp/SMS भेजना अभी चालू नहीं है। साइट खुली रहने पर रिमाइंडर स्क्रीन पर दिखते हैं, और कैलेंडर आपके फ़ोन पर अलार्म लगाता है। आप WhatsApp या SMS बटन से कोई भी रिमाइंडर ख़ुद भी भेज सकते हैं।", "Calendar": "कैलेंडर", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "हर गाँव के कैंप की तारीख़ें ऑनलाइन प्रकाशित नहीं होतीं। आपकी पंचायत या स्वास्थ्य केंद्र जिन कैंपों की घोषणा करता है, वे ऊपर दिखते हैं।", "Change": "बदलाव", "Compare reports": "रिपोर्ट की तुलना करें", "Delete this reminder?": "यह रिमाइंडर हटाएँ?", "Deleted.": "हटा दिया गया।", "Earlier report": "पहले की रिपोर्ट", "Edit": "बदलें", "Edit family": "परिवार बदलें", "Enter an age between 0 and 120.": "0 से 120 के बीच उम्र लिखें।", "Family member removed.": "परिवार का सदस्य हटा दिया गया।", "For how many days": "कितने दिनों के लिए", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "तमिलनाडु स्वास्थ्य विभाग द्वारा ग्रामीण क्षेत्रों में चलाए जाने वाले मुफ़्त निवारक स्वास्थ्य कैंप: ब्लड प्रेशर, शुगर और अन्य आम बीमारियों की जाँच, ज़रूरत पड़ने पर अस्पताल रेफ़रल के साथ।", "Health reminder": "स्वास्थ्य रिमाइंडर", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "स्वास्थ्य कर्मी घर जाकर ब्लड प्रेशर और डायबिटीज़ की जाँच करते और दवाइयाँ देते हैं, और जो लोग यात्रा नहीं कर सकते उन्हें उपशामक देखभाल और फ़िज़ियोथेरेपी देते हैं।", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "डॉक्टर से मुलाक़ातों का हिसाब रखें। रिमाइंडर 1 दिन और 2 घंटे पहले आते हैं।", "Later report": "बाद की रिपोर्ट", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS रिमाइंडर के लिए मोबाइल नंबर (वैकल्पिक)", "Next:": "अगला:", "No medicine reminders yet. Add one with the button above.": "अभी कोई दवा रिमाइंडर नहीं। ऊपर के बटन से एक जोड़ें।", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "कोई आने वाली मुलाक़ात नहीं। यहाँ बुक करें, या किसी भी रिपोर्ट में विशेषज्ञ के पास बुक दबाएँ।", "Notifications are on for this device.": "इस डिवाइस पर सूचनाएँ चालू हैं।", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "नंबर एन्क्रिप्ट करके रखे जाते हैं। संदेश सिर्फ़ यह बताते हैं कि रिमाइंडर किस लिए और कब है, जाँच के नतीजे कभी नहीं।", "Official health camp programmes in Tamil Nadu": "तमिलनाडु के आधिकारिक स्वास्थ्य कैंप कार्यक्रम", "Past and cancelled visits": "पिछली और रद्द मुलाक़ातें", "Paste the report text, or upload the report as a PDF or photo.": "रिपोर्ट का टेक्स्ट चिपकाएँ, या रिपोर्ट PDF या फ़ोटो के रूप में अपलोड करें।", "Phone": "फ़ोन", "Recently sent": "हाल में भेजे गए", "Reminder deleted.": "रिमाइंडर हटा दिया गया।", "Reminder set for": "रिमाइंडर सेट हुआ:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "डॉक्टर के बताए समय पर दवा लेने के रिमाइंडर। Health ReportMate कभी दवा या खुराक नहीं सुझाता।", "Remove {0} and all their reports and reminders?": "{0} और उनकी सभी रिपोर्ट और रिमाइंडर हटाएँ?", "Same as {0} on {1}": "{1} के {0} जितना ही", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "पूरे तमिलनाडु में विशेषज्ञ डॉक्टरों द्वारा मुफ़्त जाँच और परामर्श वाले विशेष चिकित्सा कैंप।", "Test sent. Check the phone.": "टेस्ट संदेश भेजा गया। फ़ोन देखें।", "The file is too large. Take a photo instead, or upload a smaller PDF.": "फ़ाइल बहुत बड़ी है। इसके बजाय फ़ोटो लें, या छोटी PDF अपलोड करें।", "Trend": "रुझान", "Turn on notifications": "सूचनाएँ चालू करें", "Until I delete it": "जब तक मैं न हटाऊँ", "Upload failed. Check the internet connection and try again.": "अपलोड नहीं हो सका। इंटरनेट कनेक्शन जाँचें और फिर कोशिश करें।", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "लैब की PDF अपलोड करें, रिपोर्ट की फ़ोटो लें, या रिपोर्ट का टेक्स्ट कॉपी करके नीचे चिपकाएँ। रिपोर्ट का विश्लेषण अंतर्निहित चिकित्सा भाषा नियमों से होता है और उसे एन्क्रिप्ट करके रखा जाता है।", "around": "लगभग", "e.g. after breakfast": "जैसे नाश्ते के बाद", "reports": "रिपोर्ट", "{0} days": "{0} दिन", "Better": "बेहतर", "Worse": "ख़राब", "Same": "वही", "Still normal": "अब भी सामान्य", "Up from {0} on {1}": "{1} के {0} से बढ़ा", "Down from {0} on {1}": "{1} के {0} से घटा", "Edit family member": "परिवार का सदस्य बदलें", "Saved.": "सहेजा गया।", "Family member added.": "परिवार का सदस्य जोड़ा गया।", "Add": "जोड़ें"}, "te": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "రక్త పరీక్ష, స్కాన్ లేదా ఎక్స్-రే నివేదికను జోడించండి. టెక్స్ట్ అతికించవచ్చు, ల్యాబ్ PDF అప్‌లోడ్ చేయవచ్చు, లేదా ఫోటో తీయవచ్చు.", "Add another time": "మరో సమయం జోడించండి", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "ఒక్కొక్కరి రిమైండర్‌లు వెళ్లాల్సిన నంబర్‌ను జోడించండి. మీ నంబర్ ఖాళీగా వదిలితే మీ MeiKural Sabha మొబైల్ నంబర్ ఉపయోగించబడుతుంది.", "Age and gender set the right normal ranges when a report does not print them.": "నివేదికలో సాధారణ పరిధులు ముద్రించనప్పుడు, వయసు మరియు లింగం సరైన పరిధులను నిర్ణయిస్తాయి.", "Appointment reminders": "అపాయింట్‌మెంట్ రిమైండర్‌లు", "Appointment saved": "అపాయింట్‌మెంట్ సేవ్ అయింది", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "తదుపరి శిబిరం తేదీని మీ ప్రాథమిక ఆరోగ్య కేంద్రంలో లేదా గ్రామ ఆరోగ్య నర్సును అడగండి, లేదా ఉచిత ఆరోగ్య హెల్ప్‌లైన్ 104కు కాల్ చేయండి.", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "ఈ పోర్టల్‌లో ఆటోమేటిక్ WhatsApp/SMS పంపడం ఇంకా ఆన్ చేయలేదు. సైట్ తెరిచి ఉన్నప్పుడు రిమైండర్‌లు స్క్రీన్‌పై కనిపిస్తాయి, క్యాలెండర్ మీ ఫోన్‌లో అలారం పెడుతుంది. WhatsApp లేదా SMS బటన్‌లతో ఏ రిమైండర్‌నైనా మీరే పంపవచ్చు.", "Calendar": "క్యాలెండర్", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "ప్రతి గ్రామానికి శిబిరం తేదీలు ఆన్‌లైన్‌లో ప్రచురించబడవు. మీ పంచాయతీ లేదా ఆరోగ్య కేంద్రం ప్రకటించే శిబిరాలు పైన కనిపిస్తాయి.", "Change": "మార్పు", "Compare reports": "నివేదికలను పోల్చండి", "Delete this reminder?": "ఈ రిమైండర్‌ను తొలగించాలా?", "Deleted.": "తొలగించబడింది.", "Earlier report": "ముందటి నివేదిక", "Edit": "సవరించండి", "Edit family": "కుటుంబాన్ని సవరించండి", "Enter an age between 0 and 120.": "0 నుండి 120 మధ్య వయసు నమోదు చేయండి.", "Family member removed.": "కుటుంబ సభ్యుడిని తొలగించాం.", "For how many days": "ఎన్ని రోజులు", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "తమిళనాడు ఆరోగ్య శాఖ గ్రామీణ ప్రాంతాల్లో నిర్వహించే ఉచిత నివారణ ఆరోగ్య శిబిరాలు: రక్తపోటు, షుగర్ మరియు ఇతర సాధారణ వ్యాధుల పరీక్షలు, అవసరమైతే ఆసుపత్రికి రిఫరల్.", "Health reminder": "ఆరోగ్య రిమైండర్", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "ఆరోగ్య కార్యకర్తలు ఇళ్లకు వెళ్లి రక్తపోటు, మధుమేహం పరీక్షించి మందులు ఇస్తారు; ప్రయాణించలేని వారికి పాలియేటివ్ కేర్ మరియు ఫిజియోథెరపీ అందిస్తారు.", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "డాక్టర్ సందర్శనలను గుర్తుంచుకోండి. 1 రోజు మరియు 2 గంటల ముందు రిమైండర్‌లు వస్తాయి.", "Later report": "తర్వాతి నివేదిక", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS రిమైండర్‌ల కోసం మొబైల్ నంబర్ (ఐచ్ఛికం)", "Next:": "తదుపరి:", "No medicine reminders yet. Add one with the button above.": "ఇంకా మందుల రిమైండర్‌లు లేవు. పై బటన్‌తో ఒకటి జోడించండి.", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "రాబోయే సందర్శనలు లేవు. ఇక్కడ బుక్ చేయండి, లేదా ఏ నివేదికలోనైనా నిపుణుడి పక్కన ఉన్న బుక్ నొక్కండి.", "Notifications are on for this device.": "ఈ పరికరంలో నోటిఫికేషన్‌లు ఆన్‌లో ఉన్నాయి.", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "నంబర్‌లు ఎన్‌క్రిప్ట్ చేసి నిల్వ చేయబడతాయి. సందేశాలు రిమైండర్ దేనికి, ఎప్పుడు అని మాత్రమే చెబుతాయి; పరీక్ష ఫలితాలను ఎప్పుడూ చెప్పవు.", "Official health camp programmes in Tamil Nadu": "తమిళనాడు అధికారిక ఆరోగ్య శిబిర కార్యక్రమాలు", "Past and cancelled visits": "గత మరియు రద్దయిన సందర్శనలు", "Paste the report text, or upload the report as a PDF or photo.": "నివేదిక టెక్స్ట్ అతికించండి, లేదా నివేదికను PDF లేదా ఫోటోగా అప్‌లోడ్ చేయండి.", "Phone": "ఫోన్", "Recently sent": "ఇటీవల పంపినవి", "Reminder deleted.": "రిమైండర్ తొలగించబడింది.", "Reminder set for": "రిమైండర్ సెట్ అయింది:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "డాక్టర్ సూచించిన సమయానికి మందులు తీసుకోవడానికి రిమైండర్‌లు. Health ReportMate ఎప్పుడూ మందులు లేదా మోతాదులు సూచించదు.", "Remove {0} and all their reports and reminders?": "{0}ని మరియు వారి అన్ని నివేదికలు, రిమైండర్‌లను తొలగించాలా?", "Same as {0} on {1}": "{1}న ఉన్న {0}తో సమానం", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "తమిళనాడు అంతటా నిపుణ వైద్యుల ఉచిత పరీక్షలు మరియు సంప్రదింపులతో ప్రత్యేక వైద్య శిబిరాలు.", "Test sent. Check the phone.": "పరీక్ష సందేశం పంపబడింది. ఫోన్ చూడండి.", "The file is too large. Take a photo instead, or upload a smaller PDF.": "ఫైల్ చాలా పెద్దది. బదులుగా ఫోటో తీయండి, లేదా చిన్న PDF అప్‌లోడ్ చేయండి.", "Trend": "ధోరణి", "Turn on notifications": "నోటిఫికేషన్‌లు ఆన్ చేయండి", "Until I delete it": "నేను తొలగించే వరకు", "Upload failed. Check the internet connection and try again.": "అప్‌లోడ్ విఫలమైంది. ఇంటర్నెట్ కనెక్షన్ చూసి మళ్లీ ప్రయత్నించండి.", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "ల్యాబ్ PDF అప్‌లోడ్ చేయండి, నివేదిక ఫోటో తీయండి, లేదా నివేదిక టెక్స్ట్ కాపీ చేసి కింద అతికించండి. నివేదిక అంతర్నిర్మిత వైద్య భాషా నియమాలతో విశ్లేషించబడి ఎన్‌క్రిప్ట్ చేసి నిల్వ చేయబడుతుంది.", "around": "సుమారు", "e.g. after breakfast": "ఉదా. అల్పాహారం తర్వాత", "reports": "నివేదికలు", "{0} days": "{0} రోజులు", "Better": "మెరుగైంది", "Worse": "క్షీణించింది", "Same": "అలాగే ఉంది", "Still normal": "ఇంకా సాధారణం", "Up from {0} on {1}": "{1}న ఉన్న {0} నుండి పెరిగింది", "Down from {0} on {1}": "{1}న ఉన్న {0} నుండి తగ్గింది", "Edit family member": "కుటుంబ సభ్యుడిని సవరించండి", "Saved.": "సేవ్ అయింది.", "Family member added.": "కుటుంబ సభ్యుడిని జోడించాం.", "Add": "జోడించండి"}, "kn": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "ರಕ್ತ ಪರೀಕ್ಷೆ, ಸ್ಕ್ಯಾನ್ ಅಥವಾ ಎಕ್ಸ್-ರೇ ವರದಿಯನ್ನು ಸೇರಿಸಿ. ಪಠ್ಯವನ್ನು ಅಂಟಿಸಬಹುದು, ಲ್ಯಾಬ್ PDF ಅಪ್‌ಲೋಡ್ ಮಾಡಬಹುದು ಅಥವಾ ಫೋಟೋ ತೆಗೆಯಬಹುದು.", "Add another time": "ಇನ್ನೊಂದು ಸಮಯ ಸೇರಿಸಿ", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "ಪ್ರತಿಯೊಬ್ಬರ ಜ್ಞಾಪನೆಗಳು ಹೋಗಬೇಕಾದ ಸಂಖ್ಯೆಯನ್ನು ಸೇರಿಸಿ. ನಿಮ್ಮ ಸಂಖ್ಯೆಯನ್ನು ಖಾಲಿ ಬಿಟ್ಟರೆ ನಿಮ್ಮ MeiKural Sabha ಮೊಬೈಲ್ ಸಂಖ್ಯೆ ಬಳಸಲಾಗುತ್ತದೆ.", "Age and gender set the right normal ranges when a report does not print them.": "ವರದಿಯಲ್ಲಿ ಸಾಮಾನ್ಯ ವ್ಯಾಪ್ತಿ ಮುದ್ರಿತವಾಗದಿದ್ದಾಗ, ವಯಸ್ಸು ಮತ್ತು ಲಿಂಗ ಸರಿಯಾದ ವ್ಯಾಪ್ತಿಯನ್ನು ನಿರ್ಧರಿಸುತ್ತವೆ.", "Appointment reminders": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಜ್ಞಾಪನೆಗಳು", "Appointment saved": "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಉಳಿಸಲಾಗಿದೆ", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "ಮುಂದಿನ ಶಿಬಿರದ ದಿನಾಂಕವನ್ನು ನಿಮ್ಮ ಪ್ರಾಥಮಿಕ ಆರೋಗ್ಯ ಕೇಂದ್ರದಲ್ಲಿ ಅಥವಾ ಗ್ರಾಮ ಆರೋಗ್ಯ ದಾದಿಯನ್ನು ಕೇಳಿ, ಅಥವಾ ಉಚಿತ ಆರೋಗ್ಯ ಸಹಾಯವಾಣಿ 104ಕ್ಕೆ ಕರೆ ಮಾಡಿ.", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "ಈ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ಸ್ವಯಂಚಾಲಿತ WhatsApp/SMS ಕಳುಹಿಸುವಿಕೆ ಇನ್ನೂ ಆನ್ ಆಗಿಲ್ಲ. ಸೈಟ್ ತೆರೆದಿರುವಾಗ ಜ್ಞಾಪನೆಗಳು ಪರದೆಯ ಮೇಲೆ ಕಾಣಿಸುತ್ತವೆ, ಕ್ಯಾಲೆಂಡರ್ ನಿಮ್ಮ ಫೋನ್‌ನಲ್ಲಿ ಅಲಾರಂ ಇಡುತ್ತದೆ. WhatsApp ಅಥವಾ SMS ಬಟನ್‌ಗಳಿಂದ ಯಾವುದೇ ಜ್ಞಾಪನೆಯನ್ನು ನೀವೇ ಕಳುಹಿಸಬಹುದು.", "Calendar": "ಕ್ಯಾಲೆಂಡರ್", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "ಪ್ರತಿ ಗ್ರಾಮದ ಶಿಬಿರ ದಿನಾಂಕಗಳನ್ನು ಆನ್‌ಲೈನ್‌ನಲ್ಲಿ ಪ್ರಕಟಿಸಲಾಗುವುದಿಲ್ಲ. ನಿಮ್ಮ ಪಂಚಾಯತ್ ಅಥವಾ ಆರೋಗ್ಯ ಕೇಂದ್ರ ಘೋಷಿಸುವ ಶಿಬಿರಗಳು ಮೇಲೆ ಕಾಣಿಸುತ್ತವೆ.", "Change": "ಬದಲಾವಣೆ", "Compare reports": "ವರದಿಗಳನ್ನು ಹೋಲಿಸಿ", "Delete this reminder?": "ಈ ಜ್ಞಾಪನೆಯನ್ನು ಅಳಿಸಬೇಕೇ?", "Deleted.": "ಅಳಿಸಲಾಗಿದೆ.", "Earlier report": "ಹಿಂದಿನ ವರದಿ", "Edit": "ಸಂಪಾದಿಸಿ", "Edit family": "ಕುಟುಂಬವನ್ನು ಸಂಪಾದಿಸಿ", "Enter an age between 0 and 120.": "0 ಮತ್ತು 120ರ ನಡುವಿನ ವಯಸ್ಸನ್ನು ನಮೂದಿಸಿ.", "Family member removed.": "ಕುಟುಂಬ ಸದಸ್ಯರನ್ನು ತೆಗೆದುಹಾಕಲಾಗಿದೆ.", "For how many days": "ಎಷ್ಟು ದಿನಗಳವರೆಗೆ", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "ತಮಿಳುನಾಡು ಆರೋಗ್ಯ ಇಲಾಖೆ ಗ್ರಾಮೀಣ ಪ್ರದೇಶಗಳಲ್ಲಿ ನಡೆಸುವ ಉಚಿತ ತಡೆಗಟ್ಟುವ ಆರೋಗ್ಯ ಶಿಬಿರಗಳು: ರಕ್ತದೊತ್ತಡ, ಸಕ್ಕರೆ ಮತ್ತು ಇತರ ಸಾಮಾನ್ಯ ಕಾಯಿಲೆಗಳ ತಪಾಸಣೆ, ಅಗತ್ಯವಿದ್ದರೆ ಆಸ್ಪತ್ರೆಗೆ ಶಿಫಾರಸು.", "Health reminder": "ಆರೋಗ್ಯ ಜ್ಞಾಪನೆ", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "ಆರೋಗ್ಯ ಕಾರ್ಯಕರ್ತರು ಮನೆಗಳಿಗೆ ಭೇಟಿ ನೀಡಿ ರಕ್ತದೊತ್ತಡ ಮತ್ತು ಮಧುಮೇಹ ತಪಾಸಣೆ ಮಾಡಿ ಔಷಧಿ ನೀಡುತ್ತಾರೆ; ಪ್ರಯಾಣಿಸಲಾಗದವರಿಗೆ ಉಪಶಾಮಕ ಆರೈಕೆ ಮತ್ತು ಫಿಸಿಯೋಥೆರಪಿ ನೀಡುತ್ತಾರೆ.", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "ವೈದ್ಯರ ಭೇಟಿಗಳನ್ನು ಗಮನದಲ್ಲಿಡಿ. 1 ದಿನ ಮತ್ತು 2 ಗಂಟೆ ಮೊದಲು ಜ್ಞಾಪನೆಗಳು ಬರುತ್ತವೆ.", "Later report": "ನಂತರದ ವರದಿ", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS ಜ್ಞಾಪನೆಗಳಿಗಾಗಿ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ (ಐಚ್ಛಿಕ)", "Next:": "ಮುಂದಿನದು:", "No medicine reminders yet. Add one with the button above.": "ಇನ್ನೂ ಔಷಧಿ ಜ್ಞಾಪನೆಗಳಿಲ್ಲ. ಮೇಲಿನ ಬಟನ್‌ನಿಂದ ಒಂದನ್ನು ಸೇರಿಸಿ.", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "ಮುಂಬರುವ ಭೇಟಿಗಳಿಲ್ಲ. ಇಲ್ಲಿ ಬುಕ್ ಮಾಡಿ, ಅಥವಾ ಯಾವುದೇ ವರದಿಯಲ್ಲಿ ತಜ್ಞರ ಪಕ್ಕದ ಬುಕ್ ಒತ್ತಿ.", "Notifications are on for this device.": "ಈ ಸಾಧನದಲ್ಲಿ ಅಧಿಸೂಚನೆಗಳು ಆನ್ ಆಗಿವೆ.", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "ಸಂಖ್ಯೆಗಳನ್ನು ಎನ್‌ಕ್ರಿಪ್ಟ್ ಮಾಡಿ ಸಂಗ್ರಹಿಸಲಾಗುತ್ತದೆ. ಸಂದೇಶಗಳು ಜ್ಞಾಪನೆ ಯಾವುದಕ್ಕೆ ಮತ್ತು ಯಾವಾಗ ಎಂಬುದನ್ನು ಮಾತ್ರ ಹೇಳುತ್ತವೆ, ಪರೀಕ್ಷಾ ಫಲಿತಾಂಶಗಳನ್ನು ಎಂದಿಗೂ ಹೇಳುವುದಿಲ್ಲ.", "Official health camp programmes in Tamil Nadu": "ತಮಿಳುನಾಡಿನ ಅಧಿಕೃತ ಆರೋಗ್ಯ ಶಿಬಿರ ಕಾರ್ಯಕ್ರಮಗಳು", "Past and cancelled visits": "ಹಿಂದಿನ ಮತ್ತು ರದ್ದಾದ ಭೇಟಿಗಳು", "Paste the report text, or upload the report as a PDF or photo.": "ವರದಿಯ ಪಠ್ಯವನ್ನು ಅಂಟಿಸಿ, ಅಥವಾ ವರದಿಯನ್ನು PDF ಅಥವಾ ಫೋಟೋ ಆಗಿ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.", "Phone": "ಫೋನ್", "Recently sent": "ಇತ್ತೀಚೆಗೆ ಕಳುಹಿಸಿದವು", "Reminder deleted.": "ಜ್ಞಾಪನೆ ಅಳಿಸಲಾಗಿದೆ.", "Reminder set for": "ಜ್ಞಾಪನೆ ಹೊಂದಿಸಲಾಗಿದೆ:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "ವೈದ್ಯರು ಸೂಚಿಸಿದ ಸಮಯಕ್ಕೆ ಔಷಧಿ ತೆಗೆದುಕೊಳ್ಳಲು ಜ್ಞಾಪನೆಗಳು. Health ReportMate ಎಂದಿಗೂ ಔಷಧಿ ಅಥವಾ ಪ್ರಮಾಣವನ್ನು ಸೂಚಿಸುವುದಿಲ್ಲ.", "Remove {0} and all their reports and reminders?": "{0} ಮತ್ತು ಅವರ ಎಲ್ಲಾ ವರದಿಗಳು ಹಾಗೂ ಜ್ಞಾಪನೆಗಳನ್ನು ತೆಗೆದುಹಾಕಬೇಕೇ?", "Same as {0} on {1}": "{1} ರಂದು ಇದ್ದ {0} ನಂತೆಯೇ", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "ತಮಿಳುನಾಡಿನಾದ್ಯಂತ ತಜ್ಞ ವೈದ್ಯರಿಂದ ಉಚಿತ ಪರೀಕ್ಷೆ ಮತ್ತು ಸಮಾಲೋಚನೆಯೊಂದಿಗೆ ವಿಶೇಷ ವೈದ್ಯಕೀಯ ಶಿಬಿರಗಳು.", "Test sent. Check the phone.": "ಪರೀಕ್ಷಾ ಸಂದೇಶ ಕಳುಹಿಸಲಾಗಿದೆ. ಫೋನ್ ನೋಡಿ.", "The file is too large. Take a photo instead, or upload a smaller PDF.": "ಫೈಲ್ ತುಂಬಾ ದೊಡ್ಡದಾಗಿದೆ. ಬದಲಾಗಿ ಫೋಟೋ ತೆಗೆಯಿರಿ, ಅಥವಾ ಚಿಕ್ಕ PDF ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.", "Trend": "ಪ್ರವೃತ್ತಿ", "Turn on notifications": "ಅಧಿಸೂಚನೆಗಳನ್ನು ಆನ್ ಮಾಡಿ", "Until I delete it": "ನಾನು ಅಳಿಸುವವರೆಗೆ", "Upload failed. Check the internet connection and try again.": "ಅಪ್‌ಲೋಡ್ ವಿಫಲವಾಗಿದೆ. ಇಂಟರ್ನೆಟ್ ಸಂಪರ್ಕ ಪರಿಶೀಲಿಸಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "ಲ್ಯಾಬ್ PDF ಅಪ್‌ಲೋಡ್ ಮಾಡಿ, ವರದಿಯ ಫೋಟೋ ತೆಗೆಯಿರಿ, ಅಥವಾ ವರದಿಯ ಪಠ್ಯವನ್ನು ನಕಲಿಸಿ ಕೆಳಗೆ ಅಂಟಿಸಿ. ವರದಿಯನ್ನು ಅಂತರ್ನಿರ್ಮಿತ ವೈದ್ಯಕೀಯ ಭಾಷಾ ನಿಯಮಗಳಿಂದ ವಿಶ್ಲೇಷಿಸಿ ಎನ್‌ಕ್ರಿಪ್ಟ್ ಮಾಡಿ ಸಂಗ್ರಹಿಸಲಾಗುತ್ತದೆ.", "around": "ಸುಮಾರು", "e.g. after breakfast": "ಉದಾ. ಉಪಾಹಾರದ ನಂತರ", "reports": "ವರದಿಗಳು", "{0} days": "{0} ದಿನಗಳು", "Better": "ಸುಧಾರಿಸಿದೆ", "Worse": "ಹದಗೆಟ್ಟಿದೆ", "Same": "ಹಾಗೆಯೇ ಇದೆ", "Still normal": "ಇನ್ನೂ ಸಾಮಾನ್ಯ", "Up from {0} on {1}": "{1} ರಂದು ಇದ್ದ {0} ನಿಂದ ಏರಿದೆ", "Down from {0} on {1}": "{1} ರಂದು ಇದ್ದ {0} ನಿಂದ ಇಳಿದಿದೆ", "Edit family member": "ಕುಟುಂಬ ಸದಸ್ಯರನ್ನು ಸಂಪಾದಿಸಿ", "Saved.": "ಉಳಿಸಲಾಗಿದೆ.", "Family member added.": "ಕುಟುಂಬ ಸದಸ್ಯರನ್ನು ಸೇರಿಸಲಾಗಿದೆ.", "Add": "ಸೇರಿಸಿ"}, "ml": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "രക്തപരിശോധന, സ്കാൻ അല്ലെങ്കിൽ എക്സ്-റേ റിപ്പോർട്ട് ചേർക്കുക. ടെക്സ്റ്റ് ഒട്ടിക്കാം, ലാബിന്റെ PDF അപ്‌ലോഡ് ചെയ്യാം, അല്ലെങ്കിൽ ഫോട്ടോ എടുക്കാം.", "Add another time": "മറ്റൊരു സമയം ചേർക്കുക", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "ഓരോരുത്തരുടെയും ഓർമ്മപ്പെടുത്തലുകൾ പോകേണ്ട നമ്പർ ചേർക്കുക. നിങ്ങളുടെ നമ്പർ ശൂന്യമായി വിട്ടാൽ നിങ്ങളുടെ MeiKural Sabha മൊബൈൽ നമ്പർ ഉപയോഗിക്കും.", "Age and gender set the right normal ranges when a report does not print them.": "റിപ്പോർട്ടിൽ സാധാരണ പരിധി അച്ചടിച്ചിട്ടില്ലെങ്കിൽ, പ്രായവും ലിംഗവും ശരിയായ പരിധി നിശ്ചയിക്കുന്നു.", "Appointment reminders": "അപ്പോയിന്റ്മെന്റ് ഓർമ്മപ്പെടുത്തലുകൾ", "Appointment saved": "അപ്പോയിന്റ്മെന്റ് സേവ് ചെയ്തു", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "അടുത്ത ക്യാമ്പിന്റെ തീയതി നിങ്ങളുടെ പ്രാഥമികാരോഗ്യ കേന്ദ്രത്തിലോ ഗ്രാമ ആരോഗ്യ നഴ്സിനോടോ ചോദിക്കുക, അല്ലെങ്കിൽ സൗജന്യ ആരോഗ്യ ഹെൽപ്പ്‌ലൈൻ 104-ൽ വിളിക്കുക.", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "ഈ പോർട്ടലിൽ സ്വയമേവ WhatsApp/SMS അയയ്ക്കൽ ഇതുവരെ ഓണാക്കിയിട്ടില്ല. സൈറ്റ് തുറന്നിരിക്കുമ്പോൾ ഓർമ്മപ്പെടുത്തലുകൾ സ്ക്രീനിൽ കാണിക്കും, കലണ്ടർ നിങ്ങളുടെ ഫോണിൽ അലാറം വയ്ക്കും. WhatsApp അല്ലെങ്കിൽ SMS ബട്ടണുകൾ ഉപയോഗിച്ച് ഏത് ഓർമ്മപ്പെടുത്തലും നിങ്ങൾക്ക് സ്വയം അയയ്ക്കാം.", "Calendar": "കലണ്ടർ", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "ഓരോ ഗ്രാമത്തിന്റെയും ക്യാമ്പ് തീയതികൾ ഓൺലൈനിൽ പ്രസിദ്ധീകരിക്കാറില്ല. നിങ്ങളുടെ പഞ്ചായത്തോ ആരോഗ്യ കേന്ദ്രമോ പ്രഖ്യാപിക്കുന്ന ക്യാമ്പുകൾ മുകളിൽ കാണാം.", "Change": "മാറ്റം", "Compare reports": "റിപ്പോർട്ടുകൾ താരതമ്യം ചെയ്യുക", "Delete this reminder?": "ഈ ഓർമ്മപ്പെടുത്തൽ ഇല്ലാതാക്കണോ?", "Deleted.": "ഇല്ലാതാക്കി.", "Earlier report": "മുമ്പത്തെ റിപ്പോർട്ട്", "Edit": "തിരുത്തുക", "Edit family": "കുടുംബം തിരുത്തുക", "Enter an age between 0 and 120.": "0 മുതൽ 120 വരെയുള്ള പ്രായം നൽകുക.", "Family member removed.": "കുടുംബാംഗത്തെ നീക്കം ചെയ്തു.", "For how many days": "എത്ര ദിവസത്തേക്ക്", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "തമിഴ്നാട് ആരോഗ്യ വകുപ്പ് ഗ്രാമപ്രദേശങ്ങളിൽ നടത്തുന്ന സൗജന്യ പ്രതിരോധ ആരോഗ്യ ക്യാമ്പുകൾ: രക്തസമ്മർദ്ദം, പ്രമേഹം, മറ്റ് സാധാരണ രോഗങ്ങൾ എന്നിവയുടെ പരിശോധന, ആവശ്യമെങ്കിൽ ആശുപത്രിയിലേക്ക് റഫറൽ.", "Health reminder": "ആരോഗ്യ ഓർമ്മപ്പെടുത്തൽ", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "ആരോഗ്യ പ്രവർത്തകർ വീടുകളിലെത്തി രക്തസമ്മർദ്ദവും പ്രമേഹവും പരിശോധിച്ച് മരുന്നുകൾ നൽകുന്നു; യാത്ര ചെയ്യാൻ കഴിയാത്തവർക്ക് സാന്ത്വന പരിചരണവും ഫിസിയോതെറാപ്പിയും നൽകുന്നു.", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "ഡോക്ടർ സന്ദർശനങ്ങൾ ഓർത്തുവയ്ക്കുക. 1 ദിവസവും 2 മണിക്കൂറും മുമ്പ് ഓർമ്മപ്പെടുത്തലുകൾ വരും.", "Later report": "പിന്നീടുള്ള റിപ്പോർട്ട്", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS ഓർമ്മപ്പെടുത്തലുകൾക്കുള്ള മൊബൈൽ നമ്പർ (ഐച്ഛികം)", "Next:": "അടുത്തത്:", "No medicine reminders yet. Add one with the button above.": "ഇതുവരെ മരുന്ന് ഓർമ്മപ്പെടുത്തലുകളില്ല. മുകളിലെ ബട്ടൺ ഉപയോഗിച്ച് ഒന്ന് ചേർക്കുക.", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "വരാനിരിക്കുന്ന സന്ദർശനങ്ങളില്ല. ഇവിടെ ബുക്ക് ചെയ്യുക, അല്ലെങ്കിൽ ഏത് റിപ്പോർട്ടിലും വിദഗ്ധന്റെ അടുത്തുള്ള ബുക്ക് അമർത്തുക.", "Notifications are on for this device.": "ഈ ഉപകരണത്തിൽ അറിയിപ്പുകൾ ഓണാണ്.", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "നമ്പറുകൾ എൻക്രിപ്റ്റ് ചെയ്താണ് സൂക്ഷിക്കുന്നത്. ഓർമ്മപ്പെടുത്തൽ എന്തിനാണ്, എപ്പോഴാണ് എന്നു മാത്രമേ സന്ദേശങ്ങൾ പറയൂ; പരിശോധനാ ഫലങ്ങൾ ഒരിക്കലും പറയില്ല.", "Official health camp programmes in Tamil Nadu": "തമിഴ്നാട്ടിലെ ഔദ്യോഗിക ആരോഗ്യ ക്യാമ്പ് പദ്ധതികൾ", "Past and cancelled visits": "കഴിഞ്ഞതും റദ്ദാക്കിയതുമായ സന്ദർശനങ്ങൾ", "Paste the report text, or upload the report as a PDF or photo.": "റിപ്പോർട്ടിന്റെ ടെക്സ്റ്റ് ഒട്ടിക്കുക, അല്ലെങ്കിൽ റിപ്പോർട്ട് PDF ആയോ ഫോട്ടോ ആയോ അപ്‌ലോഡ് ചെയ്യുക.", "Phone": "ഫോൺ", "Recently sent": "അടുത്തിടെ അയച്ചവ", "Reminder deleted.": "ഓർമ്മപ്പെടുത്തൽ ഇല്ലാതാക്കി.", "Reminder set for": "ഓർമ്മപ്പെടുത്തൽ സജ്ജമാക്കി:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "ഡോക്ടർ നിർദ്ദേശിച്ച സമയത്ത് മരുന്ന് കഴിക്കാനുള്ള ഓർമ്മപ്പെടുത്തലുകൾ. Health ReportMate ഒരിക്കലും മരുന്നുകളോ ഡോസുകളോ നിർദ്ദേശിക്കില്ല.", "Remove {0} and all their reports and reminders?": "{0}-നെയും അവരുടെ എല്ലാ റിപ്പോർട്ടുകളും ഓർമ്മപ്പെടുത്തലുകളും നീക്കം ചെയ്യണോ?", "Same as {0} on {1}": "{1}-ലെ {0}-ന് തുല്യം", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "തമിഴ്നാട്ടിലുടനീളം വിദഗ്ധ ഡോക്ടർമാരുടെ സൗജന്യ പരിശോധനകളും കൺസൾട്ടേഷനുകളുമുള്ള പ്രത്യേക മെഡിക്കൽ ക്യാമ്പുകൾ.", "Test sent. Check the phone.": "ടെസ്റ്റ് സന്ദേശം അയച്ചു. ഫോൺ നോക്കുക.", "The file is too large. Take a photo instead, or upload a smaller PDF.": "ഫയൽ വളരെ വലുതാണ്. പകരം ഫോട്ടോ എടുക്കുക, അല്ലെങ്കിൽ ചെറിയ PDF അപ്‌ലോഡ് ചെയ്യുക.", "Trend": "പ്രവണത", "Turn on notifications": "അറിയിപ്പുകൾ ഓണാക്കുക", "Until I delete it": "ഞാൻ ഇല്ലാതാക്കുന്നതുവരെ", "Upload failed. Check the internet connection and try again.": "അപ്‌ലോഡ് പരാജയപ്പെട്ടു. ഇന്റർനെറ്റ് കണക്ഷൻ പരിശോധിച്ച് വീണ്ടും ശ്രമിക്കുക.", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "ലാബിന്റെ PDF അപ്‌ലോഡ് ചെയ്യുക, റിപ്പോർട്ടിന്റെ ഫോട്ടോ എടുക്കുക, അല്ലെങ്കിൽ റിപ്പോർട്ടിന്റെ ടെക്സ്റ്റ് പകർത്തി താഴെ ഒട്ടിക്കുക. അന്തർനിർമ്മിത മെഡിക്കൽ ഭാഷാ നിയമങ്ങൾ ഉപയോഗിച്ച് റിപ്പോർട്ട് വിശകലനം ചെയ്ത് എൻക്രിപ്റ്റ് ചെയ്ത് സൂക്ഷിക്കുന്നു.", "around": "ഏകദേശം", "e.g. after breakfast": "ഉദാ. പ്രഭാതഭക്ഷണത്തിന് ശേഷം", "reports": "റിപ്പോർട്ടുകൾ", "{0} days": "{0} ദിവസം", "Better": "മെച്ചപ്പെട്ടു", "Worse": "മോശമായി", "Same": "മാറ്റമില്ല", "Still normal": "ഇപ്പോഴും സാധാരണം", "Up from {0} on {1}": "{1}-ലെ {0}-ൽ നിന്ന് കൂടി", "Down from {0} on {1}": "{1}-ലെ {0}-ൽ നിന്ന് കുറഞ്ഞു", "Edit family member": "കുടുംബാംഗത്തെ തിരുത്തുക", "Saved.": "സേവ് ചെയ്തു.", "Family member added.": "കുടുംബാംഗത്തെ ചേർത്തു.", "Add": "ചേർക്കുക"}, "bn": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "রক্ত পরীক্ষা, স্ক্যান বা এক্স-রে রিপোর্ট যোগ করুন। আপনি লেখা পেস্ট করতে পারেন, ল্যাবের PDF আপলোড করতে পারেন, বা ছবি তুলতে পারেন।", "Add another time": "আরেকটি সময় যোগ করুন", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "প্রত্যেকের রিমাইন্ডার যে নম্বরে যাবে তা যোগ করুন। আপনার নম্বর ফাঁকা রাখলে আপনার MeiKural Sabha মোবাইল নম্বর ব্যবহার হবে।", "Age and gender set the right normal ranges when a report does not print them.": "রিপোর্টে স্বাভাবিক সীমা ছাপা না থাকলে বয়স ও লিঙ্গ সঠিক সীমা ঠিক করে।", "Appointment reminders": "অ্যাপয়েন্টমেন্ট রিমাইন্ডার", "Appointment saved": "অ্যাপয়েন্টমেন্ট সংরক্ষিত হয়েছে", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "পরের শিবিরের তারিখ আপনার প্রাথমিক স্বাস্থ্যকেন্দ্রে বা গ্রাম স্বাস্থ্য নার্সের কাছে জিজ্ঞাসা করুন, বা বিনামূল্যের স্বাস্থ্য হেল্পলাইন 104-এ ফোন করুন।", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "এই পোর্টালে স্বয়ংক্রিয় WhatsApp/SMS পাঠানো এখনও চালু হয়নি। সাইট খোলা থাকলে রিমাইন্ডার স্ক্রিনে দেখা যায়, আর ক্যালেন্ডার আপনার ফোনে অ্যালার্ম দেয়। WhatsApp বা SMS বোতাম দিয়ে যেকোনো রিমাইন্ডার আপনি নিজেও পাঠাতে পারেন।", "Calendar": "ক্যালেন্ডার", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "প্রতিটি গ্রামের শিবিরের তারিখ অনলাইনে প্রকাশিত হয় না। আপনার পঞ্চায়েত বা স্বাস্থ্যকেন্দ্র যে শিবিরগুলি ঘোষণা করে, সেগুলি উপরে দেখা যায়।", "Change": "পরিবর্তন", "Compare reports": "রিপোর্ট তুলনা করুন", "Delete this reminder?": "এই রিমাইন্ডারটি মুছবেন?", "Deleted.": "মুছে ফেলা হয়েছে।", "Earlier report": "আগের রিপোর্ট", "Edit": "সম্পাদনা", "Edit family": "পরিবার সম্পাদনা", "Enter an age between 0 and 120.": "0 থেকে 120-এর মধ্যে বয়স লিখুন।", "Family member removed.": "পরিবারের সদস্যকে সরানো হয়েছে।", "For how many days": "কত দিনের জন্য", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "তামিলনাড়ু স্বাস্থ্য দপ্তর গ্রামাঞ্চলে বিনামূল্যে প্রতিরোধমূলক স্বাস্থ্য শিবির চালায়: রক্তচাপ, সুগার ও অন্যান্য সাধারণ রোগের পরীক্ষা, প্রয়োজনে হাসপাতালে রেফারেল।", "Health reminder": "স্বাস্থ্য রিমাইন্ডার", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "স্বাস্থ্যকর্মীরা বাড়িতে গিয়ে রক্তচাপ ও ডায়াবেটিস পরীক্ষা করে ওষুধ দেন, এবং যাঁরা যাতায়াত করতে পারেন না তাঁদের প্যালিয়েটিভ কেয়ার ও ফিজিওথেরাপি দেন।", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "ডাক্তার দেখানোর হিসাব রাখুন। রিমাইন্ডার 1 দিন ও 2 ঘণ্টা আগে আসে।", "Later report": "পরের রিপোর্ট", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS রিমাইন্ডারের জন্য মোবাইল নম্বর (ঐচ্ছিক)", "Next:": "পরবর্তী:", "No medicine reminders yet. Add one with the button above.": "এখনও কোনো ওষুধের রিমাইন্ডার নেই। উপরের বোতাম দিয়ে একটি যোগ করুন।", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "কোনো আসন্ন সাক্ষাৎ নেই। এখানে বুক করুন, বা যেকোনো রিপোর্টে বিশেষজ্ঞের পাশে বুক চাপুন।", "Notifications are on for this device.": "এই ডিভাইসে বিজ্ঞপ্তি চালু আছে।", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "নম্বরগুলি এনক্রিপ্ট করে রাখা হয়। বার্তায় শুধু রিমাইন্ডার কীসের জন্য এবং কখন তা বলা হয়, পরীক্ষার ফল কখনও নয়।", "Official health camp programmes in Tamil Nadu": "তামিলনাড়ুর সরকারি স্বাস্থ্য শিবির কর্মসূচি", "Past and cancelled visits": "অতীত ও বাতিল সাক্ষাৎ", "Paste the report text, or upload the report as a PDF or photo.": "রিপোর্টের লেখা পেস্ট করুন, বা রিপোর্টটি PDF বা ছবি হিসেবে আপলোড করুন।", "Phone": "ফোন", "Recently sent": "সম্প্রতি পাঠানো", "Reminder deleted.": "রিমাইন্ডার মুছে ফেলা হয়েছে।", "Reminder set for": "রিমাইন্ডার সেট হয়েছে:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "ডাক্তারের দেওয়া সময়ে ওষুধ খাওয়ার রিমাইন্ডার। Health ReportMate কখনও ওষুধ বা ডোজ সুপারিশ করে না।", "Remove {0} and all their reports and reminders?": "{0} এবং তাঁর সব রিপোর্ট ও রিমাইন্ডার সরাবেন?", "Same as {0} on {1}": "{1}-এর {0}-এর সমান", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "সারা তামিলনাড়ুতে বিশেষজ্ঞ ডাক্তারদের বিনামূল্যে পরীক্ষা ও পরামর্শসহ বিশেষ চিকিৎসা শিবির।", "Test sent. Check the phone.": "পরীক্ষামূলক বার্তা পাঠানো হয়েছে। ফোন দেখুন।", "The file is too large. Take a photo instead, or upload a smaller PDF.": "ফাইলটি খুব বড়। তার বদলে ছবি তুলুন, বা ছোট PDF আপলোড করুন।", "Trend": "প্রবণতা", "Turn on notifications": "বিজ্ঞপ্তি চালু করুন", "Until I delete it": "যতক্ষণ না আমি মুছি", "Upload failed. Check the internet connection and try again.": "আপলোড ব্যর্থ হয়েছে। ইন্টারনেট সংযোগ দেখে আবার চেষ্টা করুন।", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "ল্যাবের PDF আপলোড করুন, রিপোর্টের ছবি তুলুন, বা রিপোর্টের লেখা কপি করে নিচে পেস্ট করুন। রিপোর্টটি অন্তর্নির্মিত চিকিৎসা ভাষার নিয়মে বিশ্লেষণ করে এনক্রিপ্ট করে রাখা হয়।", "around": "প্রায়", "e.g. after breakfast": "যেমন জলখাবারের পরে", "reports": "রিপোর্ট", "{0} days": "{0} দিন", "Better": "ভালো হয়েছে", "Worse": "খারাপ হয়েছে", "Same": "একই", "Still normal": "এখনও স্বাভাবিক", "Up from {0} on {1}": "{1}-এর {0} থেকে বেড়েছে", "Down from {0} on {1}": "{1}-এর {0} থেকে কমেছে", "Edit family member": "পরিবারের সদস্য সম্পাদনা", "Saved.": "সংরক্ষিত হয়েছে।", "Family member added.": "পরিবারের সদস্য যোগ হয়েছে।", "Add": "যোগ করুন"}, "mr": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "रक्त तपासणी, स्कॅन किंवा एक्स-रे अहवाल जोडा. तुम्ही मजकूर चिकटवू शकता, लॅबची PDF अपलोड करू शकता किंवा फोटो काढू शकता.", "Add another time": "आणखी एक वेळ जोडा", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "प्रत्येकाची स्मरणपत्रे ज्या नंबरवर जावीत तो जोडा. तुमचा नंबर रिकामा ठेवल्यास तुमचा MeiKural Sabha मोबाइल नंबर वापरला जाईल.", "Age and gender set the right normal ranges when a report does not print them.": "अहवालात सामान्य मर्यादा छापलेली नसल्यास वय आणि लिंग योग्य मर्यादा ठरवतात.", "Appointment reminders": "भेटीची स्मरणपत्रे", "Appointment saved": "भेट जतन केली", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "पुढील शिबिराची तारीख तुमच्या प्राथमिक आरोग्य केंद्रात किंवा ग्राम आरोग्य परिचारिकेला विचारा, किंवा मोफत आरोग्य हेल्पलाइन 104 वर कॉल करा.", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "या पोर्टलवर स्वयंचलित WhatsApp/SMS पाठवणे अजून सुरू नाही. साइट उघडी असताना स्मरणपत्रे स्क्रीनवर दिसतात आणि कॅलेंडर तुमच्या फोनवर अलार्म लावते. WhatsApp किंवा SMS बटणांनी कोणतेही स्मरणपत्र तुम्ही स्वतःही पाठवू शकता.", "Calendar": "कॅलेंडर", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "प्रत्येक गावाच्या शिबिराच्या तारखा ऑनलाइन प्रकाशित होत नाहीत. तुमची पंचायत किंवा आरोग्य केंद्र जाहीर करते ती शिबिरे वर दिसतात.", "Change": "बदल", "Compare reports": "अहवालांची तुलना करा", "Delete this reminder?": "हे स्मरणपत्र हटवायचे?", "Deleted.": "हटवले.", "Earlier report": "आधीचा अहवाल", "Edit": "संपादित करा", "Edit family": "कुटुंब संपादित करा", "Enter an age between 0 and 120.": "0 ते 120 मधील वय लिहा.", "Family member removed.": "कुटुंबातील सदस्य काढला.", "For how many days": "किती दिवसांसाठी", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "तमिळनाडू आरोग्य विभागातर्फे ग्रामीण भागात चालवली जाणारी मोफत प्रतिबंधात्मक आरोग्य शिबिरे: रक्तदाब, साखर आणि इतर सामान्य आजारांची तपासणी, गरज असल्यास रुग्णालयात संदर्भ.", "Health reminder": "आरोग्य स्मरणपत्र", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "आरोग्य कर्मचारी घरी जाऊन रक्तदाब व मधुमेह तपासतात आणि औषधे देतात, तसेच प्रवास करू न शकणाऱ्यांना उपशामक काळजी व फिजिओथेरपी देतात.", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "डॉक्टरांच्या भेटींचा मागोवा ठेवा. स्मरणपत्रे 1 दिवस आणि 2 तास आधी येतात.", "Later report": "नंतरचा अहवाल", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS स्मरणपत्रांसाठी मोबाइल नंबर (ऐच्छिक)", "Next:": "पुढील:", "No medicine reminders yet. Add one with the button above.": "अजून औषध स्मरणपत्रे नाहीत. वरील बटणाने एक जोडा.", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "आगामी भेटी नाहीत. येथे बुक करा, किंवा कोणत्याही अहवालात तज्ज्ञाशेजारी बुक दाबा.", "Notifications are on for this device.": "या डिव्हाइसवर सूचना सुरू आहेत.", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "नंबर एन्क्रिप्ट करून ठेवले जातात. संदेश फक्त स्मरणपत्र कशासाठी आणि केव्हा आहे ते सांगतात, तपासणीचे निकाल कधीच नाही.", "Official health camp programmes in Tamil Nadu": "तमिळनाडूचे अधिकृत आरोग्य शिबिर कार्यक्रम", "Past and cancelled visits": "मागील आणि रद्द भेटी", "Paste the report text, or upload the report as a PDF or photo.": "अहवालाचा मजकूर चिकटवा, किंवा अहवाल PDF किंवा फोटो म्हणून अपलोड करा.", "Phone": "फोन", "Recently sent": "अलीकडे पाठवलेले", "Reminder deleted.": "स्मरणपत्र हटवले.", "Reminder set for": "स्मरणपत्र सेट केले:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "डॉक्टरांनी सांगितलेल्या वेळी औषध घेण्यासाठी स्मरणपत्रे. Health ReportMate कधीही औषधे किंवा डोस सुचवत नाही.", "Remove {0} and all their reports and reminders?": "{0} आणि त्यांचे सर्व अहवाल व स्मरणपत्रे काढायची?", "Same as {0} on {1}": "{1} रोजीच्या {0} इतकेच", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "संपूर्ण तमिळनाडूत तज्ज्ञ डॉक्टरांकडून मोफत तपासणी व सल्ल्यासह विशेष वैद्यकीय शिबिरे.", "Test sent. Check the phone.": "चाचणी संदेश पाठवला. फोन पाहा.", "The file is too large. Take a photo instead, or upload a smaller PDF.": "फाइल खूप मोठी आहे. त्याऐवजी फोटो काढा, किंवा लहान PDF अपलोड करा.", "Trend": "कल", "Turn on notifications": "सूचना सुरू करा", "Until I delete it": "मी हटवेपर्यंत", "Upload failed. Check the internet connection and try again.": "अपलोड अयशस्वी झाले. इंटरनेट कनेक्शन तपासून पुन्हा प्रयत्न करा.", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "लॅबची PDF अपलोड करा, अहवालाचा फोटो काढा, किंवा अहवालाचा मजकूर कॉपी करून खाली चिकटवा. अहवालाचे विश्लेषण अंगभूत वैद्यकीय भाषा नियमांनी होते आणि तो एन्क्रिप्ट करून ठेवला जातो.", "around": "सुमारे", "e.g. after breakfast": "उदा. नाश्त्यानंतर", "reports": "अहवाल", "{0} days": "{0} दिवस", "Better": "सुधारले", "Worse": "बिघडले", "Same": "तसेच", "Still normal": "अजूनही सामान्य", "Up from {0} on {1}": "{1} रोजीच्या {0} वरून वाढले", "Down from {0} on {1}": "{1} रोजीच्या {0} वरून कमी झाले", "Edit family member": "कुटुंबातील सदस्य संपादित करा", "Saved.": "जतन केले.", "Family member added.": "कुटुंबातील सदस्य जोडला.", "Add": "जोडा"}, "gu": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "બ્લડ ટેસ્ટ, સ્કેન અથવા એક્સ-રે રિપોર્ટ ઉમેરો. તમે લખાણ પેસ્ટ કરી શકો, લેબની PDF અપલોડ કરી શકો, અથવા ફોટો લઈ શકો.", "Add another time": "બીજો સમય ઉમેરો", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "દરેક વ્યક્તિના રિમાઇન્ડર જે નંબર પર જવા જોઈએ તે ઉમેરો. તમારો નંબર ખાલી રાખશો તો તમારો MeiKural Sabha મોબાઇલ નંબર વપરાશે.", "Age and gender set the right normal ranges when a report does not print them.": "રિપોર્ટમાં સામાન્ય શ્રેણી છાપેલી ન હોય ત્યારે ઉંમર અને લિંગ સાચી શ્રેણી નક્કી કરે છે.", "Appointment reminders": "એપોઇન્ટમેન્ટ રિમાઇન્ડર", "Appointment saved": "એપોઇન્ટમેન્ટ સાચવી", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "આગામી કેમ્પની તારીખ તમારા પ્રાથમિક આરોગ્ય કેન્દ્રમાં અથવા ગ્રામ આરોગ્ય નર્સને પૂછો, અથવા મફત આરોગ્ય હેલ્પલાઇન 104 પર કૉલ કરો.", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "આ પોર્ટલ પર આપમેળે WhatsApp/SMS મોકલવાનું હજી ચાલુ નથી. સાઇટ ખુલ્લી હોય ત્યારે રિમાઇન્ડર સ્ક્રીન પર દેખાય છે, અને કૅલેન્ડર તમારા ફોનમાં એલાર્મ મૂકે છે. WhatsApp અથવા SMS બટનથી કોઈપણ રિમાઇન્ડર તમે જાતે પણ મોકલી શકો છો.", "Calendar": "કૅલેન્ડર", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "દરેક ગામની કેમ્પ તારીખો ઓનલાઇન પ્રકાશિત થતી નથી. તમારી પંચાયત અથવા આરોગ્ય કેન્દ્ર જાહેર કરે તે કેમ્પ ઉપર દેખાય છે.", "Change": "ફેરફાર", "Compare reports": "રિપોર્ટની સરખામણી કરો", "Delete this reminder?": "આ રિમાઇન્ડર કાઢી નાખવું છે?", "Deleted.": "કાઢી નાખ્યું.", "Earlier report": "પહેલાનો રિપોર્ટ", "Edit": "ફેરફાર કરો", "Edit family": "પરિવારમાં ફેરફાર કરો", "Enter an age between 0 and 120.": "0 થી 120 વચ્ચેની ઉંમર લખો.", "Family member removed.": "પરિવારના સભ્યને દૂર કર્યા.", "For how many days": "કેટલા દિવસ માટે", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "તમિલનાડુ આરોગ્ય વિભાગ દ્વારા ગ્રામીણ વિસ્તારોમાં ચલાવાતા મફત નિવારક આરોગ્ય કેમ્પ: બ્લડ પ્રેશર, સુગર અને અન્ય સામાન્ય રોગોની તપાસ, જરૂર પડે તો હોસ્પિટલ રેફરલ.", "Health reminder": "આરોગ્ય રિમાઇન્ડર", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "આરોગ્ય કર્મચારીઓ ઘરે જઈને બ્લડ પ્રેશર અને ડાયાબિટીસ તપાસી દવાઓ આપે છે, અને જેઓ મુસાફરી કરી શકતા નથી તેમને પેલિએટિવ કેર અને ફિઝિયોથેરાપી આપે છે.", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "ડૉક્ટરની મુલાકાતોનો હિસાબ રાખો. રિમાઇન્ડર 1 દિવસ અને 2 કલાક પહેલાં આવે છે.", "Later report": "પછીનો રિપોર્ટ", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS રિમાઇન્ડર માટે મોબાઇલ નંબર (વૈકલ્પિક)", "Next:": "આગળ:", "No medicine reminders yet. Add one with the button above.": "હજી કોઈ દવા રિમાઇન્ડર નથી. ઉપરના બટનથી એક ઉમેરો.", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "કોઈ આગામી મુલાકાત નથી. અહીં બુક કરો, અથવા કોઈપણ રિપોર્ટમાં નિષ્ણાતની બાજુમાં બુક દબાવો.", "Notifications are on for this device.": "આ ડિવાઇસ પર સૂચનાઓ ચાલુ છે.", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "નંબર એન્ક્રિપ્ટ કરીને રાખવામાં આવે છે. સંદેશા ફક્ત રિમાઇન્ડર શેના માટે અને ક્યારે છે તે કહે છે, તપાસનાં પરિણામો ક્યારેય નહીં.", "Official health camp programmes in Tamil Nadu": "તમિલનાડુના સત્તાવાર આરોગ્ય કેમ્પ કાર્યક્રમો", "Past and cancelled visits": "પાછલી અને રદ થયેલી મુલાકાતો", "Paste the report text, or upload the report as a PDF or photo.": "રિપોર્ટનું લખાણ પેસ્ટ કરો, અથવા રિપોર્ટ PDF કે ફોટો તરીકે અપલોડ કરો.", "Phone": "ફોન", "Recently sent": "તાજેતરમાં મોકલેલા", "Reminder deleted.": "રિમાઇન્ડર કાઢી નાખ્યું.", "Reminder set for": "રિમાઇન્ડર સેટ થયું:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "ડૉક્ટરે કહેલા સમયે દવા લેવા માટે રિમાઇન્ડર. Health ReportMate ક્યારેય દવા કે ડોઝ સૂચવતું નથી.", "Remove {0} and all their reports and reminders?": "{0} અને તેમના બધા રિપોર્ટ અને રિમાઇન્ડર દૂર કરવા છે?", "Same as {0} on {1}": "{1} ના {0} જેટલું જ", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "સમગ્ર તમિલનાડુમાં નિષ્ણાત ડૉક્ટરો દ્વારા મફત તપાસ અને સલાહ સાથેના વિશેષ તબીબી કેમ્પ.", "Test sent. Check the phone.": "ટેસ્ટ સંદેશ મોકલ્યો. ફોન જુઓ.", "The file is too large. Take a photo instead, or upload a smaller PDF.": "ફાઇલ બહુ મોટી છે. તેના બદલે ફોટો લો, અથવા નાની PDF અપલોડ કરો.", "Trend": "વલણ", "Turn on notifications": "સૂચનાઓ ચાલુ કરો", "Until I delete it": "હું કાઢી નાખું ત્યાં સુધી", "Upload failed. Check the internet connection and try again.": "અપલોડ નિષ્ફળ ગયું. ઇન્ટરનેટ કનેક્શન તપાસીને ફરી પ્રયાસ કરો.", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "લેબની PDF અપલોડ કરો, રિપોર્ટનો ફોટો લો, અથવા રિપોર્ટનું લખાણ કૉપિ કરીને નીચે પેસ્ટ કરો. રિપોર્ટનું વિશ્લેષણ બિલ્ટ-ઇન તબીબી ભાષા નિયમોથી થાય છે અને તેને એન્ક્રિપ્ટ કરીને રાખવામાં આવે છે.", "around": "લગભગ", "e.g. after breakfast": "દા.ત. નાસ્તા પછી", "reports": "રિપોર્ટ", "{0} days": "{0} દિવસ", "Better": "સુધારો", "Worse": "બગડ્યું", "Same": "એટલું જ", "Still normal": "હજી સામાન્ય", "Up from {0} on {1}": "{1} ના {0} થી વધ્યું", "Down from {0} on {1}": "{1} ના {0} થી ઘટ્યું", "Edit family member": "પરિવારના સભ્યમાં ફેરફાર કરો", "Saved.": "સાચવ્યું.", "Family member added.": "પરિવારના સભ્ય ઉમેર્યા.", "Add": "ઉમેરો"}, "pa": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "ਖ਼ੂਨ ਦੀ ਜਾਂਚ, ਸਕੈਨ ਜਾਂ ਐਕਸ-ਰੇ ਰਿਪੋਰਟ ਜੋੜੋ। ਤੁਸੀਂ ਲਿਖਤ ਪੇਸਟ ਕਰ ਸਕਦੇ ਹੋ, ਲੈਬ ਦੀ PDF ਅੱਪਲੋਡ ਕਰ ਸਕਦੇ ਹੋ, ਜਾਂ ਫ਼ੋਟੋ ਲੈ ਸਕਦੇ ਹੋ।", "Add another time": "ਇੱਕ ਹੋਰ ਸਮਾਂ ਜੋੜੋ", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "ਹਰ ਵਿਅਕਤੀ ਦੇ ਰੀਮਾਈਂਡਰ ਜਿਸ ਨੰਬਰ 'ਤੇ ਜਾਣ, ਉਹ ਜੋੜੋ। ਆਪਣਾ ਨੰਬਰ ਖ਼ਾਲੀ ਛੱਡਣ 'ਤੇ ਤੁਹਾਡਾ MeiKural Sabha ਮੋਬਾਈਲ ਨੰਬਰ ਵਰਤਿਆ ਜਾਵੇਗਾ।", "Age and gender set the right normal ranges when a report does not print them.": "ਜਦੋਂ ਰਿਪੋਰਟ ਵਿੱਚ ਆਮ ਸੀਮਾ ਛਪੀ ਨਾ ਹੋਵੇ, ਉਮਰ ਅਤੇ ਲਿੰਗ ਸਹੀ ਸੀਮਾ ਤੈਅ ਕਰਦੇ ਹਨ।", "Appointment reminders": "ਮੁਲਾਕਾਤ ਰੀਮਾਈਂਡਰ", "Appointment saved": "ਮੁਲਾਕਾਤ ਸੰਭਾਲੀ ਗਈ", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "ਅਗਲੇ ਕੈਂਪ ਦੀ ਤਾਰੀਖ਼ ਆਪਣੇ ਮੁੱਢਲੇ ਸਿਹਤ ਕੇਂਦਰ ਜਾਂ ਪਿੰਡ ਦੀ ਸਿਹਤ ਨਰਸ ਤੋਂ ਪੁੱਛੋ, ਜਾਂ ਮੁਫ਼ਤ ਸਿਹਤ ਹੈਲਪਲਾਈਨ 104 'ਤੇ ਕਾਲ ਕਰੋ।", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "ਇਸ ਪੋਰਟਲ 'ਤੇ ਆਪਣੇ-ਆਪ WhatsApp/SMS ਭੇਜਣਾ ਅਜੇ ਚਾਲੂ ਨਹੀਂ ਹੈ। ਸਾਈਟ ਖੁੱਲ੍ਹੀ ਹੋਣ 'ਤੇ ਰੀਮਾਈਂਡਰ ਸਕ੍ਰੀਨ 'ਤੇ ਦਿਸਦੇ ਹਨ, ਅਤੇ ਕੈਲੰਡਰ ਤੁਹਾਡੇ ਫ਼ੋਨ 'ਤੇ ਅਲਾਰਮ ਲਾਉਂਦਾ ਹੈ। WhatsApp ਜਾਂ SMS ਬਟਨਾਂ ਨਾਲ ਕੋਈ ਵੀ ਰੀਮਾਈਂਡਰ ਤੁਸੀਂ ਆਪ ਵੀ ਭੇਜ ਸਕਦੇ ਹੋ।", "Calendar": "ਕੈਲੰਡਰ", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "ਹਰ ਪਿੰਡ ਦੇ ਕੈਂਪ ਦੀਆਂ ਤਾਰੀਖ਼ਾਂ ਆਨਲਾਈਨ ਪ੍ਰਕਾਸ਼ਿਤ ਨਹੀਂ ਹੁੰਦੀਆਂ। ਤੁਹਾਡੀ ਪੰਚਾਇਤ ਜਾਂ ਸਿਹਤ ਕੇਂਦਰ ਜਿਹੜੇ ਕੈਂਪਾਂ ਦਾ ਐਲਾਨ ਕਰਦਾ ਹੈ, ਉਹ ਉੱਪਰ ਦਿਸਦੇ ਹਨ।", "Change": "ਬਦਲਾਅ", "Compare reports": "ਰਿਪੋਰਟਾਂ ਦੀ ਤੁਲਨਾ ਕਰੋ", "Delete this reminder?": "ਕੀ ਇਹ ਰੀਮਾਈਂਡਰ ਮਿਟਾਉਣਾ ਹੈ?", "Deleted.": "ਮਿਟਾ ਦਿੱਤਾ।", "Earlier report": "ਪਹਿਲੀ ਰਿਪੋਰਟ", "Edit": "ਸੋਧੋ", "Edit family": "ਪਰਿਵਾਰ ਸੋਧੋ", "Enter an age between 0 and 120.": "0 ਤੋਂ 120 ਵਿਚਕਾਰ ਉਮਰ ਲਿਖੋ।", "Family member removed.": "ਪਰਿਵਾਰ ਦਾ ਮੈਂਬਰ ਹਟਾ ਦਿੱਤਾ।", "For how many days": "ਕਿੰਨੇ ਦਿਨਾਂ ਲਈ", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "ਤਮਿਲਨਾਡੂ ਸਿਹਤ ਵਿਭਾਗ ਵੱਲੋਂ ਪੇਂਡੂ ਇਲਾਕਿਆਂ ਵਿੱਚ ਚਲਾਏ ਜਾਂਦੇ ਮੁਫ਼ਤ ਰੋਕਥਾਮ ਸਿਹਤ ਕੈਂਪ: ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ, ਸ਼ੂਗਰ ਅਤੇ ਹੋਰ ਆਮ ਬਿਮਾਰੀਆਂ ਦੀ ਜਾਂਚ, ਲੋੜ ਪੈਣ 'ਤੇ ਹਸਪਤਾਲ ਰੈਫ਼ਰਲ।", "Health reminder": "ਸਿਹਤ ਰੀਮਾਈਂਡਰ", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "ਸਿਹਤ ਕਰਮਚਾਰੀ ਘਰਾਂ ਵਿੱਚ ਜਾ ਕੇ ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ ਅਤੇ ਸ਼ੂਗਰ ਦੀ ਜਾਂਚ ਕਰਕੇ ਦਵਾਈਆਂ ਦਿੰਦੇ ਹਨ, ਅਤੇ ਜੋ ਲੋਕ ਸਫ਼ਰ ਨਹੀਂ ਕਰ ਸਕਦੇ ਉਨ੍ਹਾਂ ਨੂੰ ਪੈਲੀਏਟਿਵ ਦੇਖਭਾਲ ਅਤੇ ਫ਼ਿਜ਼ੀਓਥੈਰੇਪੀ ਦਿੰਦੇ ਹਨ।", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "ਡਾਕਟਰ ਦੀਆਂ ਮੁਲਾਕਾਤਾਂ ਦਾ ਹਿਸਾਬ ਰੱਖੋ। ਰੀਮਾਈਂਡਰ 1 ਦਿਨ ਅਤੇ 2 ਘੰਟੇ ਪਹਿਲਾਂ ਆਉਂਦੇ ਹਨ।", "Later report": "ਬਾਅਦ ਦੀ ਰਿਪੋਰਟ", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS ਰੀਮਾਈਂਡਰਾਂ ਲਈ ਮੋਬਾਈਲ ਨੰਬਰ (ਚੋਣਵਾਂ)", "Next:": "ਅਗਲਾ:", "No medicine reminders yet. Add one with the button above.": "ਅਜੇ ਕੋਈ ਦਵਾਈ ਰੀਮਾਈਂਡਰ ਨਹੀਂ। ਉੱਪਰਲੇ ਬਟਨ ਨਾਲ ਇੱਕ ਜੋੜੋ।", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "ਕੋਈ ਆਉਣ ਵਾਲੀ ਮੁਲਾਕਾਤ ਨਹੀਂ। ਇੱਥੇ ਬੁੱਕ ਕਰੋ, ਜਾਂ ਕਿਸੇ ਵੀ ਰਿਪੋਰਟ ਵਿੱਚ ਮਾਹਿਰ ਦੇ ਕੋਲ ਬੁੱਕ ਦਬਾਓ।", "Notifications are on for this device.": "ਇਸ ਡਿਵਾਈਸ 'ਤੇ ਸੂਚਨਾਵਾਂ ਚਾਲੂ ਹਨ।", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "ਨੰਬਰ ਐਨਕ੍ਰਿਪਟ ਕਰਕੇ ਰੱਖੇ ਜਾਂਦੇ ਹਨ। ਸੁਨੇਹੇ ਸਿਰਫ਼ ਦੱਸਦੇ ਹਨ ਕਿ ਰੀਮਾਈਂਡਰ ਕਿਸ ਲਈ ਅਤੇ ਕਦੋਂ ਹੈ, ਜਾਂਚ ਦੇ ਨਤੀਜੇ ਕਦੇ ਨਹੀਂ।", "Official health camp programmes in Tamil Nadu": "ਤਮਿਲਨਾਡੂ ਦੇ ਸਰਕਾਰੀ ਸਿਹਤ ਕੈਂਪ ਪ੍ਰੋਗਰਾਮ", "Past and cancelled visits": "ਪਿਛਲੀਆਂ ਅਤੇ ਰੱਦ ਮੁਲਾਕਾਤਾਂ", "Paste the report text, or upload the report as a PDF or photo.": "ਰਿਪੋਰਟ ਦੀ ਲਿਖਤ ਪੇਸਟ ਕਰੋ, ਜਾਂ ਰਿਪੋਰਟ PDF ਜਾਂ ਫ਼ੋਟੋ ਵਜੋਂ ਅੱਪਲੋਡ ਕਰੋ।", "Phone": "ਫ਼ੋਨ", "Recently sent": "ਹਾਲ ਹੀ ਵਿੱਚ ਭੇਜੇ", "Reminder deleted.": "ਰੀਮਾਈਂਡਰ ਮਿਟਾ ਦਿੱਤਾ।", "Reminder set for": "ਰੀਮਾਈਂਡਰ ਸੈੱਟ ਹੋਇਆ:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "ਡਾਕਟਰ ਵੱਲੋਂ ਦੱਸੇ ਸਮੇਂ 'ਤੇ ਦਵਾਈ ਲੈਣ ਦੇ ਰੀਮਾਈਂਡਰ। Health ReportMate ਕਦੇ ਦਵਾਈ ਜਾਂ ਖ਼ੁਰਾਕ ਨਹੀਂ ਸੁਝਾਉਂਦਾ।", "Remove {0} and all their reports and reminders?": "ਕੀ {0} ਅਤੇ ਉਨ੍ਹਾਂ ਦੀਆਂ ਸਾਰੀਆਂ ਰਿਪੋਰਟਾਂ ਅਤੇ ਰੀਮਾਈਂਡਰ ਹਟਾਉਣੇ ਹਨ?", "Same as {0} on {1}": "{1} ਦੇ {0} ਜਿੰਨਾ ਹੀ", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "ਪੂਰੇ ਤਮਿਲਨਾਡੂ ਵਿੱਚ ਮਾਹਿਰ ਡਾਕਟਰਾਂ ਵੱਲੋਂ ਮੁਫ਼ਤ ਜਾਂਚ ਅਤੇ ਸਲਾਹ ਵਾਲੇ ਵਿਸ਼ੇਸ਼ ਮੈਡੀਕਲ ਕੈਂਪ।", "Test sent. Check the phone.": "ਟੈਸਟ ਸੁਨੇਹਾ ਭੇਜਿਆ। ਫ਼ੋਨ ਦੇਖੋ।", "The file is too large. Take a photo instead, or upload a smaller PDF.": "ਫ਼ਾਈਲ ਬਹੁਤ ਵੱਡੀ ਹੈ। ਇਸ ਦੀ ਥਾਂ ਫ਼ੋਟੋ ਲਓ, ਜਾਂ ਛੋਟੀ PDF ਅੱਪਲੋਡ ਕਰੋ।", "Trend": "ਰੁਝਾਨ", "Turn on notifications": "ਸੂਚਨਾਵਾਂ ਚਾਲੂ ਕਰੋ", "Until I delete it": "ਜਦ ਤੱਕ ਮੈਂ ਨਾ ਮਿਟਾਵਾਂ", "Upload failed. Check the internet connection and try again.": "ਅੱਪਲੋਡ ਨਹੀਂ ਹੋ ਸਕਿਆ। ਇੰਟਰਨੈੱਟ ਕਨੈਕਸ਼ਨ ਜਾਂਚ ਕੇ ਮੁੜ ਕੋਸ਼ਿਸ਼ ਕਰੋ।", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "ਲੈਬ ਦੀ PDF ਅੱਪਲੋਡ ਕਰੋ, ਰਿਪੋਰਟ ਦੀ ਫ਼ੋਟੋ ਲਓ, ਜਾਂ ਰਿਪੋਰਟ ਦੀ ਲਿਖਤ ਕਾਪੀ ਕਰਕੇ ਹੇਠਾਂ ਪੇਸਟ ਕਰੋ। ਰਿਪੋਰਟ ਦਾ ਵਿਸ਼ਲੇਸ਼ਣ ਅੰਦਰੂਨੀ ਮੈਡੀਕਲ ਭਾਸ਼ਾ ਨਿਯਮਾਂ ਨਾਲ ਹੁੰਦਾ ਹੈ ਅਤੇ ਇਸ ਨੂੰ ਐਨਕ੍ਰਿਪਟ ਕਰਕੇ ਰੱਖਿਆ ਜਾਂਦਾ ਹੈ।", "around": "ਲਗਭਗ", "e.g. after breakfast": "ਜਿਵੇਂ ਨਾਸ਼ਤੇ ਤੋਂ ਬਾਅਦ", "reports": "ਰਿਪੋਰਟਾਂ", "{0} days": "{0} ਦਿਨ", "Better": "ਬਿਹਤਰ", "Worse": "ਮਾੜਾ", "Same": "ਉਹੀ", "Still normal": "ਅਜੇ ਵੀ ਆਮ", "Up from {0} on {1}": "{1} ਦੇ {0} ਤੋਂ ਵਧਿਆ", "Down from {0} on {1}": "{1} ਦੇ {0} ਤੋਂ ਘਟਿਆ", "Edit family member": "ਪਰਿਵਾਰ ਦਾ ਮੈਂਬਰ ਸੋਧੋ", "Saved.": "ਸੰਭਾਲਿਆ ਗਿਆ।", "Family member added.": "ਪਰਿਵਾਰ ਦਾ ਮੈਂਬਰ ਜੋੜਿਆ ਗਿਆ।", "Add": "ਜੋੜੋ"}, "or": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "ରକ୍ତ ପରୀକ୍ଷା, ସ୍କାନ କିମ୍ବା ଏକ୍ସ-ରେ ରିପୋର୍ଟ ଯୋଡ଼ନ୍ତୁ। ଆପଣ ଲେଖା ପେଷ୍ଟ କରିପାରିବେ, ଲ୍ୟାବର PDF ଅପଲୋଡ କରିପାରିବେ, କିମ୍ବା ଫଟୋ ଉଠାଇପାରିବେ।", "Add another time": "ଆଉ ଏକ ସମୟ ଯୋଡ଼ନ୍ତୁ", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "ପ୍ରତ୍ୟେକଙ୍କ ସ୍ମାରକ ଯେଉଁ ନମ୍ବରକୁ ଯିବ ତାହା ଯୋଡ଼ନ୍ତୁ। ଆପଣଙ୍କ ନମ୍ବର ଖାଲି ରଖିଲେ ଆପଣଙ୍କ MeiKural Sabha ମୋବାଇଲ ନମ୍ବର ବ୍ୟବହାର ହେବ।", "Age and gender set the right normal ranges when a report does not print them.": "ରିପୋର୍ଟରେ ସାଧାରଣ ସୀମା ଛପା ହୋଇନଥିଲେ, ବୟସ ଓ ଲିଙ୍ଗ ଠିକ ସୀମା ସ୍ଥିର କରେ।", "Appointment reminders": "ଆପଏଣ୍ଟମେଣ୍ଟ ସ୍ମାରକ", "Appointment saved": "ଆପଏଣ୍ଟମେଣ୍ଟ ସଞ୍ଚୟ ହେଲା", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "ପରବର୍ତ୍ତୀ ଶିବିରର ତାରିଖ ଆପଣଙ୍କ ପ୍ରାଥମିକ ସ୍ୱାସ୍ଥ୍ୟ କେନ୍ଦ୍ରରେ କିମ୍ବା ଗ୍ରାମ ସ୍ୱାସ୍ଥ୍ୟ ନର୍ସଙ୍କୁ ପଚାରନ୍ତୁ, କିମ୍ବା ମାଗଣା ସ୍ୱାସ୍ଥ୍ୟ ହେଲ୍ପଲାଇନ 104କୁ କଲ କରନ୍ତୁ।", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "ଏହି ପୋର୍ଟାଲରେ ସ୍ୱୟଂଚାଳିତ WhatsApp/SMS ପଠାଇବା ଏପର୍ଯ୍ୟନ୍ତ ଚାଲୁ ହୋଇନାହିଁ। ସାଇଟ ଖୋଲା ଥିବାବେଳେ ସ୍ମାରକ ସ୍କ୍ରିନରେ ଦେଖାଯାଏ, ଏବଂ କ୍ୟାଲେଣ୍ଡର ଆପଣଙ୍କ ଫୋନରେ ଆଲାର୍ମ ରଖେ। WhatsApp କିମ୍ବା SMS ବଟନ ଦ୍ୱାରା ଯେକୌଣସି ସ୍ମାରକ ଆପଣ ନିଜେ ମଧ୍ୟ ପଠାଇପାରିବେ।", "Calendar": "କ୍ୟାଲେଣ୍ଡର", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "ପ୍ରତ୍ୟେକ ଗାଁର ଶିବିର ତାରିଖ ଅନଲାଇନରେ ପ୍ରକାଶିତ ହୁଏ ନାହିଁ। ଆପଣଙ୍କ ପଞ୍ଚାୟତ କିମ୍ବା ସ୍ୱାସ୍ଥ୍ୟ କେନ୍ଦ୍ର ଘୋଷଣା କରୁଥିବା ଶିବିରଗୁଡ଼ିକ ଉପରେ ଦେଖାଯାଏ।", "Change": "ପରିବର୍ତ୍ତନ", "Compare reports": "ରିପୋର୍ଟ ତୁଳନା କରନ୍ତୁ", "Delete this reminder?": "ଏହି ସ୍ମାରକ ବିଲୋପ କରିବେ କି?", "Deleted.": "ବିଲୋପ ହେଲା।", "Earlier report": "ପୂର୍ବ ରିପୋର୍ଟ", "Edit": "ସମ୍ପାଦନ", "Edit family": "ପରିବାର ସମ୍ପାଦନ", "Enter an age between 0 and 120.": "0 ରୁ 120 ମଧ୍ୟରେ ବୟସ ଲେଖନ୍ତୁ।", "Family member removed.": "ପରିବାର ସଦସ୍ୟଙ୍କୁ ହଟାଗଲା।", "For how many days": "କେତେ ଦିନ ପାଇଁ", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "ତାମିଲନାଡୁ ସ୍ୱାସ୍ଥ୍ୟ ବିଭାଗ ଗ୍ରାମାଞ୍ଚଳରେ ଚଳାଉଥିବା ମାଗଣା ପ୍ରତିଷେଧକ ସ୍ୱାସ୍ଥ୍ୟ ଶିବିର: ରକ୍ତଚାପ, ସୁଗାର ଓ ଅନ୍ୟ ସାଧାରଣ ରୋଗର ପରୀକ୍ଷା, ଆବଶ୍ୟକ ହେଲେ ହସ୍ପିଟାଲକୁ ରେଫରାଲ।", "Health reminder": "ସ୍ୱାସ୍ଥ୍ୟ ସ୍ମାରକ", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "ସ୍ୱାସ୍ଥ୍ୟ କର୍ମୀମାନେ ଘରକୁ ଯାଇ ରକ୍ତଚାପ ଓ ମଧୁମେହ ପରୀକ୍ଷା କରି ଔଷଧ ଦିଅନ୍ତି, ଏବଂ ଯାତ୍ରା କରିପାରୁନଥିବା ଲୋକଙ୍କୁ ପାଲିଏଟିଭ କେୟାର ଓ ଫିଜିଓଥେରାପି ଦିଅନ୍ତି।", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "ଡାକ୍ତର ସାକ୍ଷାତର ହିସାବ ରଖନ୍ତୁ। ସ୍ମାରକ 1 ଦିନ ଓ 2 ଘଣ୍ଟା ପୂର୍ବରୁ ଆସେ।", "Later report": "ପରବର୍ତ୍ତୀ ରିପୋର୍ଟ", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS ସ୍ମାରକ ପାଇଁ ମୋବାଇଲ ନମ୍ବର (ଇଚ୍ଛାଧୀନ)", "Next:": "ପରବର୍ତ୍ତୀ:", "No medicine reminders yet. Add one with the button above.": "ଏପର୍ଯ୍ୟନ୍ତ କୌଣସି ଔଷଧ ସ୍ମାରକ ନାହିଁ। ଉପର ବଟନରେ ଗୋଟିଏ ଯୋଡ଼ନ୍ତୁ।", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "କୌଣସି ଆଗାମୀ ସାକ୍ଷାତ ନାହିଁ। ଏଠାରେ ବୁକ କରନ୍ତୁ, କିମ୍ବା ଯେକୌଣସି ରିପୋର୍ଟରେ ବିଶେଷଜ୍ଞଙ୍କ ପାଖରେ ବୁକ ଦବାନ୍ତୁ।", "Notifications are on for this device.": "ଏହି ଡିଭାଇସରେ ବିଜ୍ଞପ୍ତି ଚାଲୁ ଅଛି।", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "ନମ୍ବରଗୁଡ଼ିକ ଏନକ୍ରିପ୍ଟ କରି ରଖାଯାଏ। ବାର୍ତ୍ତା କେବଳ ସ୍ମାରକ କାହା ପାଇଁ ଓ କେବେ ତାହା କହେ, ପରୀକ୍ଷା ଫଳାଫଳ କେବେ ନୁହେଁ।", "Official health camp programmes in Tamil Nadu": "ତାମିଲନାଡୁର ସରକାରୀ ସ୍ୱାସ୍ଥ୍ୟ ଶିବିର କାର୍ଯ୍ୟକ୍ରମ", "Past and cancelled visits": "ଅତୀତ ଓ ବାତିଲ ସାକ୍ଷାତ", "Paste the report text, or upload the report as a PDF or photo.": "ରିପୋର୍ଟର ଲେଖା ପେଷ୍ଟ କରନ୍ତୁ, କିମ୍ବା ରିପୋର୍ଟକୁ PDF କିମ୍ବା ଫଟୋ ଭାବେ ଅପଲୋଡ କରନ୍ତୁ।", "Phone": "ଫୋନ", "Recently sent": "ନିକଟରେ ପଠାଯାଇଥିବା", "Reminder deleted.": "ସ୍ମାରକ ବିଲୋପ ହେଲା।", "Reminder set for": "ସ୍ମାରକ ସେଟ ହେଲା:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "ଡାକ୍ତର କହିଥିବା ସମୟରେ ଔଷଧ ଖାଇବା ପାଇଁ ସ୍ମାରକ। Health ReportMate କେବେ ଔଷଧ କିମ୍ବା ମାତ୍ରା ପରାମର୍ଶ ଦିଏ ନାହିଁ।", "Remove {0} and all their reports and reminders?": "{0} ଏବଂ ତାଙ୍କର ସମସ୍ତ ରିପୋର୍ଟ ଓ ସ୍ମାରକ ହଟାଇବେ କି?", "Same as {0} on {1}": "{1} ର {0} ସହ ସମାନ", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "ସମଗ୍ର ତାମିଲନାଡୁରେ ବିଶେଷଜ୍ଞ ଡାକ୍ତରଙ୍କ ମାଗଣା ପରୀକ୍ଷା ଓ ପରାମର୍ଶ ସହ ବିଶେଷ ଚିକିତ୍ସା ଶିବିର।", "Test sent. Check the phone.": "ପରୀକ୍ଷା ବାର୍ତ୍ତା ପଠାଗଲା। ଫୋନ ଦେଖନ୍ତୁ।", "The file is too large. Take a photo instead, or upload a smaller PDF.": "ଫାଇଲଟି ବହୁତ ବଡ଼। ତା ବଦଳରେ ଫଟୋ ଉଠାନ୍ତୁ, କିମ୍ବା ଛୋଟ PDF ଅପଲୋଡ କରନ୍ତୁ।", "Trend": "ଧାରା", "Turn on notifications": "ବିଜ୍ଞପ୍ତି ଚାଲୁ କରନ୍ତୁ", "Until I delete it": "ମୁଁ ବିଲୋପ କରିବା ପର୍ଯ୍ୟନ୍ତ", "Upload failed. Check the internet connection and try again.": "ଅପଲୋଡ ବିଫଳ ହେଲା। ଇଣ୍ଟରନେଟ ସଂଯୋଗ ଯାଞ୍ଚ କରି ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ।", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "ଲ୍ୟାବର PDF ଅପଲୋଡ କରନ୍ତୁ, ରିପୋର୍ଟର ଫଟୋ ଉଠାନ୍ତୁ, କିମ୍ବା ରିପୋର୍ଟର ଲେଖା କପି କରି ତଳେ ପେଷ୍ଟ କରନ୍ତୁ। ରିପୋର୍ଟକୁ ଅନ୍ତର୍ନିର୍ମିତ ଚିକିତ୍ସା ଭାଷା ନିୟମରେ ବିଶ୍ଳେଷଣ କରି ଏନକ୍ରିପ୍ଟ କରି ରଖାଯାଏ।", "around": "ପ୍ରାୟ", "e.g. after breakfast": "ଯଥା ଜଳଖିଆ ପରେ", "reports": "ରିପୋର୍ଟ", "{0} days": "{0} ଦିନ", "Better": "ଉନ୍ନତ", "Worse": "ଖରାପ", "Same": "ସମାନ", "Still normal": "ଏବେ ବି ସାଧାରଣ", "Up from {0} on {1}": "{1} ର {0} ରୁ ବଢ଼ିଛି", "Down from {0} on {1}": "{1} ର {0} ରୁ କମିଛି", "Edit family member": "ପରିବାର ସଦସ୍ୟ ସମ୍ପାଦନ", "Saved.": "ସଞ୍ଚୟ ହେଲା।", "Family member added.": "ପରିବାର ସଦସ୍ୟ ଯୋଡ଼ାଗଲା।", "Add": "ଯୋଡ଼ନ୍ତୁ"}, "ur": {"Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.": "خون کا ٹیسٹ، اسکین یا ایکس رے رپورٹ شامل کریں۔ آپ متن چسپاں کر سکتے ہیں، لیب کی PDF اپ لوڈ کر سکتے ہیں، یا تصویر لے سکتے ہیں۔", "Add another time": "ایک اور وقت شامل کریں", "Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty.": "ہر شخص کی یاد دہانیاں جس نمبر پر جائیں، وہ شامل کریں۔ اپنا نمبر خالی چھوڑنے پر آپ کا MeiKural Sabha موبائل نمبر استعمال ہوگا۔", "Age and gender set the right normal ranges when a report does not print them.": "جب رپورٹ میں نارمل حد چھپی نہ ہو تو عمر اور جنس صحیح حد طے کرتی ہیں۔", "Appointment reminders": "ملاقات کی یاد دہانیاں", "Appointment saved": "ملاقات محفوظ ہو گئی", "Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline.": "اگلے کیمپ کی تاریخ اپنے بنیادی صحت مرکز یا گاؤں کی ہیلتھ نرس سے پوچھیں، یا مفت ہیلتھ ہیلپ لائن 104 پر کال کریں۔", "Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons.": "اس پورٹل پر خودکار WhatsApp/SMS بھیجنا ابھی چالو نہیں ہے۔ سائٹ کھلی ہونے پر یاد دہانیاں اسکرین پر نظر آتی ہیں، اور کیلنڈر آپ کے فون پر الارم لگاتا ہے۔ WhatsApp یا SMS بٹن سے کوئی بھی یاد دہانی آپ خود بھی بھیج سکتے ہیں۔", "Calendar": "کیلنڈر", "Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above.": "ہر گاؤں کے کیمپ کی تاریخیں آن لائن شائع نہیں ہوتیں۔ آپ کی پنچایت یا صحت مرکز جن کیمپوں کا اعلان کرتا ہے، وہ اوپر نظر آتے ہیں۔", "Change": "تبدیلی", "Compare reports": "رپورٹوں کا موازنہ کریں", "Delete this reminder?": "یہ یاد دہانی حذف کریں؟", "Deleted.": "حذف ہو گیا۔", "Earlier report": "پہلے کی رپورٹ", "Edit": "ترمیم کریں", "Edit family": "خاندان میں ترمیم کریں", "Enter an age between 0 and 120.": "0 سے 120 کے درمیان عمر لکھیں۔", "Family member removed.": "خاندان کا فرد ہٹا دیا گیا۔", "For how many days": "کتنے دنوں کے لیے", "Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed.": "تمل ناڈو محکمہ صحت کی جانب سے دیہی علاقوں میں لگائے جانے والے مفت احتیاطی صحت کیمپ: بلڈ پریشر، شوگر اور دیگر عام بیماریوں کی جانچ، ضرورت پڑنے پر اسپتال ریفرل۔", "Health reminder": "صحت کی یاد دہانی", "Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel.": "ہیلتھ ورکر گھروں پر جا کر بلڈ پریشر اور ذیابیطس کی جانچ کرتے اور دوائیں دیتے ہیں، اور جو لوگ سفر نہیں کر سکتے انہیں تسکینی نگہداشت اور فزیوتھراپی دیتے ہیں۔", "Keep track of doctor visits. Reminders come 1 day and 2 hours before.": "ڈاکٹر سے ملاقاتوں کا حساب رکھیں۔ یاد دہانیاں 1 دن اور 2 گھنٹے پہلے آتی ہیں۔", "Later report": "بعد کی رپورٹ", "Mobile number for WhatsApp/SMS reminders (optional)": "WhatsApp/SMS یاد دہانیوں کے لیے موبائل نمبر (اختیاری)", "Next:": "اگلا:", "No medicine reminders yet. Add one with the button above.": "ابھی کوئی دوا کی یاد دہانی نہیں۔ اوپر کے بٹن سے ایک شامل کریں۔", "No upcoming visits. Book one here, or tap Book next to a specialist on any report.": "کوئی آنے والی ملاقات نہیں۔ یہاں بک کریں، یا کسی بھی رپورٹ میں ماہر کے پاس بک دبائیں۔", "Notifications are on for this device.": "اس آلے پر اطلاعات چالو ہیں۔", "Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.": "نمبر انکرپٹ کر کے محفوظ کیے جاتے ہیں۔ پیغامات صرف یہ بتاتے ہیں کہ یاد دہانی کس لیے اور کب ہے، ٹیسٹ کے نتائج کبھی نہیں۔", "Official health camp programmes in Tamil Nadu": "تمل ناڈو کے سرکاری صحت کیمپ پروگرام", "Past and cancelled visits": "پچھلی اور منسوخ ملاقاتیں", "Paste the report text, or upload the report as a PDF or photo.": "رپورٹ کا متن چسپاں کریں، یا رپورٹ PDF یا تصویر کی شکل میں اپ لوڈ کریں۔", "Phone": "فون", "Recently sent": "حال ہی میں بھیجے گئے", "Reminder deleted.": "یاد دہانی حذف ہو گئی۔", "Reminder set for": "یاد دہانی سیٹ ہو گئی:", "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses.": "ڈاکٹر کے بتائے وقت پر دوا لینے کی یاد دہانیاں۔ Health ReportMate کبھی دوا یا خوراک تجویز نہیں کرتا۔", "Remove {0} and all their reports and reminders?": "{0} اور ان کی تمام رپورٹیں اور یاد دہانیاں ہٹائیں؟", "Same as {0} on {1}": "{1} کے {0} جتنا ہی", "Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors.": "پورے تمل ناڈو میں ماہر ڈاکٹروں کی مفت جانچ اور مشورے والے خصوصی طبی کیمپ۔", "Test sent. Check the phone.": "ٹیسٹ پیغام بھیج دیا گیا۔ فون دیکھیں۔", "The file is too large. Take a photo instead, or upload a smaller PDF.": "فائل بہت بڑی ہے۔ اس کے بجائے تصویر لیں، یا چھوٹی PDF اپ لوڈ کریں۔", "Trend": "رجحان", "Turn on notifications": "اطلاعات چالو کریں", "Until I delete it": "جب تک میں حذف نہ کروں", "Upload failed. Check the internet connection and try again.": "اپ لوڈ ناکام ہو گیا۔ انٹرنیٹ کنکشن چیک کر کے دوبارہ کوشش کریں۔", "Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.": "لیب کی PDF اپ لوڈ کریں، رپورٹ کی تصویر لیں، یا رپورٹ کا متن کاپی کر کے نیچے چسپاں کریں۔ رپورٹ کا تجزیہ بلٹ اِن طبی زبان کے اصولوں سے ہوتا ہے اور اسے انکرپٹ کر کے محفوظ کیا جاتا ہے۔", "around": "تقریباً", "e.g. after breakfast": "مثلاً ناشتے کے بعد", "reports": "رپورٹیں", "{0} days": "{0} دن", "Better": "بہتر", "Worse": "خراب", "Same": "وہی", "Still normal": "اب بھی نارمل", "Up from {0} on {1}": "{1} کے {0} سے بڑھا", "Down from {0} on {1}": "{1} کے {0} سے گھٹا", "Edit family member": "خاندان کے فرد میں ترمیم کریں", "Saved.": "محفوظ ہو گیا۔", "Family member added.": "خاندان کا فرد شامل ہو گیا۔", "Add": "شامل کریں"}})) HR_TX[l] = Object.assign(HR_TX[l] || {}, m);
for (const [l, m] of Object.entries({"ta": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate அறிக்கைகளை எளிய சொற்களில் விளக்குகிறது. இது மருத்துவர் அல்ல; நோயறிதலோ மருந்துப் பரிந்துரையோ செய்யாது. அனைத்தையும் உங்கள் மருத்துவரிடம் உறுதிப்படுத்துங்கள். அவசரநிலையில் 108 அல்லது 112-ஐ அழையுங்கள்."}, "hi": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate रिपोर्ट को आसान शब्दों में समझाता है। यह डॉक्टर नहीं है और न बीमारी का निदान करता है, न दवा लिखता है। सब कुछ अपने डॉक्टर से पक्का करें। आपातकाल में 108 या 112 पर कॉल करें।"}, "te": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate నివేదికలను సులభమైన మాటల్లో వివరిస్తుంది. ఇది డాక్టర్ కాదు; రోగనిర్ధారణ చేయదు, మందులు సూచించదు. అన్నింటినీ మీ డాక్టర్‌తో నిర్ధారించుకోండి. అత్యవసర పరిస్థితిలో 108 లేదా 112కు కాల్ చేయండి."}, "kn": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate ವರದಿಗಳನ್ನು ಸರಳ ಪದಗಳಲ್ಲಿ ವಿವರಿಸುತ್ತದೆ. ಇದು ವೈದ್ಯರಲ್ಲ; ರೋಗನಿರ್ಣಯ ಮಾಡುವುದಿಲ್ಲ, ಔಷಧಿ ಸೂಚಿಸುವುದಿಲ್ಲ. ಎಲ್ಲವನ್ನೂ ನಿಮ್ಮ ವೈದ್ಯರೊಂದಿಗೆ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ. ತುರ್ತು ಸಂದರ್ಭದಲ್ಲಿ 108 ಅಥವಾ 112ಕ್ಕೆ ಕರೆ ಮಾಡಿ."}, "ml": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate റിപ്പോർട്ടുകൾ ലളിതമായ വാക്കുകളിൽ വിശദീകരിക്കുന്നു. ഇത് ഡോക്ടറല്ല; രോഗനിർണയം നടത്തുകയോ മരുന്ന് നിർദ്ദേശിക്കുകയോ ചെയ്യില്ല. എല്ലാം നിങ്ങളുടെ ഡോക്ടറുമായി ഉറപ്പാക്കുക. അടിയന്തര സാഹചര്യത്തിൽ 108 അല്ലെങ്കിൽ 112-ൽ വിളിക്കുക."}, "bn": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate রিপোর্ট সহজ ভাষায় বুঝিয়ে দেয়। এটি ডাক্তার নয়, রোগনির্ণয় করে না বা ওষুধ লেখে না। সবকিছু আপনার ডাক্তারের সঙ্গে মিলিয়ে নিন। জরুরি অবস্থায় 108 বা 112-এ ফোন করুন।"}, "mr": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate अहवाल सोप्या शब्दांत समजावतो. हा डॉक्टर नाही; निदान करत नाही किंवा औषध लिहून देत नाही. सर्व काही तुमच्या डॉक्टरांकडून खात्री करून घ्या. आणीबाणीत 108 किंवा 112 वर कॉल करा."}, "gu": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate રિપોર્ટને સરળ શબ્દોમાં સમજાવે છે. તે ડૉક્ટર નથી; નિદાન કરતું નથી કે દવા લખતું નથી. બધું તમારા ડૉક્ટર પાસે ખાતરી કરો. કટોકટીમાં 108 અથવા 112 પર કૉલ કરો."}, "pa": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate ਰਿਪੋਰਟਾਂ ਨੂੰ ਸੌਖੇ ਸ਼ਬਦਾਂ ਵਿੱਚ ਸਮਝਾਉਂਦਾ ਹੈ। ਇਹ ਡਾਕਟਰ ਨਹੀਂ ਹੈ; ਨਾ ਬਿਮਾਰੀ ਦੀ ਪਛਾਣ ਕਰਦਾ ਹੈ, ਨਾ ਦਵਾਈ ਲਿਖਦਾ ਹੈ। ਸਭ ਕੁਝ ਆਪਣੇ ਡਾਕਟਰ ਤੋਂ ਪੱਕਾ ਕਰੋ। ਐਮਰਜੈਂਸੀ ਵਿੱਚ 108 ਜਾਂ 112 'ਤੇ ਕਾਲ ਕਰੋ।"}, "or": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate ରିପୋର୍ଟକୁ ସରଳ ଶବ୍ଦରେ ବୁଝାଏ। ଏହା ଡାକ୍ତର ନୁହେଁ; ରୋଗ ନିର୍ଣ୍ଣୟ କରେ ନାହିଁ କିମ୍ବା ଔଷଧ ଲେଖେ ନାହିଁ। ସବୁକିଛି ଆପଣଙ୍କ ଡାକ୍ତରଙ୍କ ସହ ନିଶ୍ଚିତ କରନ୍ତୁ। ଜରୁରୀ ଅବସ୍ଥାରେ 108 କିମ୍ବା 112କୁ କଲ କରନ୍ତୁ।"}, "ur": {"Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe. Please confirm everything with your doctor. In an emergency call 108 or 112.": "Health ReportMate رپورٹوں کو آسان الفاظ میں سمجھاتا ہے۔ یہ ڈاکٹر نہیں ہے؛ نہ تشخیص کرتا ہے، نہ دوا تجویز کرتا ہے۔ سب کچھ اپنے ڈاکٹر سے تصدیق کریں۔ ہنگامی صورت میں 108 یا 112 پر کال کریں۔"}})) HR_TX[l] = Object.assign(HR_TX[l] || {}, m);
const HR_SYNC = {};  // labels available without the server pack (camps page, tabs), so nothing shows in English while it loads
const hrSync = () => HR_SYNC[LANG] || (HR_SYNC[LANG] = Object.assign({}, (typeof HRM_EXTRA !== "undefined" && HRM_EXTRA[LANG]) || {}, HR_TX[LANG] || {}));
const ht = (s, ...a) => { let o = (HR.lang === LANG && HR.map && HR.map[s]) || (LANG !== "en" && hrSync()[s]) || s; a.forEach((x, i) => { o = o.split("{" + i + "}").join(x); }); return LANG === "en" ? o : o.split("MeiKural Sabha").join(t("brand_name")); };
const HR_LEVEL = [["Normal", "ok"], ["Worth noting", "w"], ["See a doctor soon", "b"], ["Urgent", "b"]];
const hrLevel = l => HR_LEVEL[Math.max(0, Math.min(3, l | 0))];
const hrDate = iso => { if (!iso) return "–"; const d = new Date(iso + "T00:00:00Z"); return isNaN(d) ? esc(iso) : new Intl.DateTimeFormat(loc(), { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }).format(d); };
const hrWho = m => m ? (m.is_self ? ht("Me") : m.name) : "";
const hrCur = () => HR.members.find(m => m.id === HR.member) || HR.members.find(m => m.is_self) || HR.members[0];

async function hrLoadText() {
  if (HR.lang === LANG) return;
  let map = {};
  if (LANG !== "en") { try { map = await api("/api/hrm/pack/" + LANG) || {}; } catch (e) { map = {}; } }
  HR.map = Object.assign(map, (typeof HRM_EXTRA !== "undefined" && HRM_EXTRA[LANG]) || {}, HR_TX[LANG] || {});
  HR.lang = LANG;
}
// Tabs shown at the top of the Health camps page for citizens: "Health camps" | "My health reports"
const healthTabs = () => "";  // the page tabs at the top (Schemes & welfare) already link Health camps and My medical reports

async function pgHealthReports(v, alive) {
  await hrLoadText(); if (!alive()) return;
  $$('[data-r="health"]').forEach(a => a.classList.add("on"));
  v.innerHTML = page(t("n_health"), "", `${healthTabs("reports")}<div id="hrBody"><div class="empty">${t("loading")}</div></div>`);
  const box = $("#hrBody", v);
  try { HR.members = await api("/api/hrm/members"); }
  catch (e) { if (!alive()) return; if (e.status === 423) return hrLock(box, alive); box.innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; return; }
  if (!alive()) return;
  if (!HR.members.some(m => m.id === HR.member)) HR.member = (HR.members.find(m => m.is_self) || HR.members[0] || {}).id;
  // Reminder texts (WhatsApp/SMS/on screen) are written by the server in the profile's language: keep it in step with the site language.
  if (HR.plang !== LANG) { try { await api("/api/hrm/me", { method: "PUT", body: { language: LANG } }); HR.plang = LANG; } catch (e) {} }
  if (!HR.status) { try { HR.status = await api("/api/hrm/status"); } catch (e) { HR.status = { max_upload_mb: 10 }; } }
  // Shortcuts from the Health camps page: #hrm?v=add (upload a report), ?v=trends (results and charts), ?v=family (add a member)
  const qv = new URLSearchParams(location.hash.split("?")[1] || "").get("v");
  if (qv === "add" || qv === "trends") HR.view = qv; else if (qv === "family") HR.view = "list";
  await hrShow(box, alive);
  if (qv === "family" && alive()) $("#hrAddM", box)?.click();
}
function hrGo(box, alive, view, rid) { HR.view = view; HR.rid = rid ?? null; hrShow(box, alive); box.scrollIntoView({ block: "start", behavior: "smooth" }); }
async function hrShow(box, alive) {
  box.innerHTML = `<div class="empty">${t("loading")}</div>`;
  try {
    if (HR.view === "report" && HR.rid) await hrReport(box, alive);
    else if (HR.view === "add") await hrAdd(box, alive);
    else if (HR.view === "trends") await hrTrends(box, alive);
    else if (HR.view === "ask") await hrAsk(box, alive);
    else if (HR.view === "compare") await hrCompare(box, alive);
    else if (HR.view === "care") await hrCare(box, alive);
    else await hrList(box, alive);
  } catch (e) { if (!alive()) return; if (e.status === 423) return hrLock(box, alive); box.innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; }
}
const hrPeople = () => `<div class="hr-people">${HR.members.map(m => `<button type="button" class="chip${m.id === HR.member ? " on" : ""}" data-m="${m.id}">${esc(hrWho(m))}${m.is_self ? "" : ` <small>${esc(ht(m.relation))}</small>`}</button>`).join("")}<button type="button" class="chip add" id="hrAddM">+ ${esc(ht("Add a family member"))}</button><button type="button" class="chip add" id="hrEdM">✎ ${esc(ht("Edit family"))}</button></div>`;
const hrBar = cur => `<div class="hr-bar">${[["list", "All reports"], ["add", "Upload Medical Report"], ["compare", "Compare reports"], ["trends", "Health Trends"], ["ask", "AI Health Assistant"], ["care", "Reminders"]]
  .map(([k, l]) => `<button type="button" class="btn ${cur === k ? "p" : "o"} sm" data-v="${k}">${esc(ht(l))}</button>`).join("")}</div>`;
function hrWire(box, alive) {
  $$("[data-v]", box).forEach(b => b.addEventListener("click", () => hrGo(box, alive, b.dataset.v)));
  $$("[data-m]", box).forEach(b => b.addEventListener("click", () => { HR.member = +b.dataset.m; hrShow(box, alive); }));
  $("#hrAddM", box)?.addEventListener("click", () => hrMemberDlg(box, alive));
  $("#hrEdM", box)?.addEventListener("click", () => hrFamilyDlg(box, alive));
}
const hrNote = () => `<p class="hint">🔒 ${esc(ht("Only you can see your health reports. Panchayat officials cannot."))}</p>`;
const hrDisclaimer = () => `<p class="hr-disc" role="note">${esc(ht((HR.status && HR.status.disclaimer) || "Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe."))}</p>`;

async function hrList(box, alive) {
  const m = hrCur(), reps = await api("/api/hrm/reports" + (m ? "?member_id=" + m.id : "")); if (!alive()) return;
  box.innerHTML = `${hrBar("list")}${hrPeople()}${hrNote()}
    ${reps.length ? `<div class="card">${reps.map(r => { const L = hrLevel(r.level); return `<button type="button" class="li hr-item" data-r="${r.id}"><span><b>${esc(ht(r.title))}</b><br><small class="muted">${esc(hrWho(m))} · ${hrDate(r.report_date)}</small></span>${pill(L[1], ht(L[0]))}</button>`; }).join("")}</div>`
      : `<div class="card">${empty(ht("No reports here yet"))}<p class="muted">${esc(ht("Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo."))}</p><button type="button" class="btn p" data-v="add">${esc(ht("Upload Medical Report"))}</button></div>`}`;
  hrWire(box, alive);
  $$(".hr-item", box).forEach(b => b.addEventListener("click", () => hrGo(box, alive, "report", +b.dataset.r)));
}

// ---- photos: pick several, take them with the camera, remove any of them; read them in the browser (offline OCR)
function hrShrink(file, maxSide = 2000, quality = 0.85) {  // phone photos are resized in the browser before upload (Vercel takes up to 4.5 MB a request)
  return new Promise(res => {
    if (!file.type.startsWith("image/") || (file.size < 900e3 && file.type === "image/jpeg")) return res(file);
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => { const k = Math.min(1, maxSide / Math.max(img.width, img.height)), c = document.createElement("canvas");
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k); const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
      c.toBlob(b => { URL.revokeObjectURL(url); res(b ? new File([b], (file.name || "photo").replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" }) : file); }, "image/jpeg", quality); };
    img.onerror = () => { URL.revokeObjectURL(url); res(file); };
    img.src = url;
  });
}
const hrMobile = () => /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent));
// A list of chosen photos/files with thumbnails and a remove button on each. Returns { items(), clear() }.
function hrPicker(el, onChange) {
  const items = [], max = (HR.status && HR.status.max_files) || 12;
  el.innerHTML = `<div class="hr-thumbs" aria-live="polite"></div>
    <p class="mini"><label class="btn o sm" style="cursor:pointer">📎 ${esc(ht("Choose photos or PDF"))}<input type="file" multiple accept=".pdf,.txt,.png,.jpg,.jpeg,.webp,application/pdf,image/*" hidden></label>
    <button type="button" class="btn o sm hr-cam">📷 ${esc(ht("Take a photo"))}</button><input type="file" accept="image/*" capture="environment" class="hr-camin" hidden></p>`;
  const thumbs = $(".hr-thumbs", el);
  const draw = () => {
    thumbs.innerHTML = items.map((x, i) => `<figure class="hr-thumb">${x.url ? `<img src="${x.url}" alt="">` : `<span class="doc">${esc((x.file.name.split(".").pop() || "file").toUpperCase())}</span>`}
      <figcaption>${esc(x.file.name)}</figcaption><button type="button" class="x" data-i="${i}" aria-label="${esc(ht("Remove"))}">✕</button></figure>`).join("");
    onChange && onChange(items.length);
  };
  const add = list => { for (const f of list) { if (items.length >= max) { toast(ht("Up to {0} photos or files per report.", max), true); break; }
    items.push({ file: f, url: f.type.startsWith("image/") ? URL.createObjectURL(f) : null }); } draw(); };
  $('input[multiple]', el).addEventListener("change", e => { add([...e.target.files]); e.target.value = ""; });
  $(".hr-camin", el).addEventListener("change", e => { add([...e.target.files]); e.target.value = ""; });
  $(".hr-cam", el).addEventListener("click", () => {
    if (hrMobile() || !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)) return $(".hr-camin", el).click();  // phone: its own camera app
    hrWebcam(add, () => $(".hr-camin", el).click());
  });
  thumbs.addEventListener("click", e => { const b = e.target.closest(".x"); if (!b) return; const [x] = items.splice(+b.dataset.i, 1); if (x && x.url) URL.revokeObjectURL(x.url); draw(); });
  draw();
  return { items: () => items.map(x => x.file), clear: () => { items.splice(0).forEach(x => x.url && URL.revokeObjectURL(x.url)); draw(); } };
}
// Laptop / desktop webcam: live preview, take as many pictures as needed.
async function hrWebcam(add, fallback) {
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false }); }
  catch (e) { toast(ht("Camera not available. Choose a photo instead."), true); return fallback(); }
  const b = openDlg(ht("Take a photo"), `<video class="hr-video" autoplay playsinline muted></video>
    <p class="mini"><button type="button" class="btn p" id="hrSnap">📷 ${esc(ht("Capture"))}</button> <button type="button" class="btn o" id="hrSnapDone">${esc(ht("Done"))}</button> <span class="muted" id="hrSnapN"></span></p>`, true);
  const v = $(".hr-video", b); v.srcObject = stream; let n = 0;
  const stop = () => stream.getTracks().forEach(t => t.stop());
  dlg.addEventListener("close", stop, { once: true });
  $("#hrSnap", b).addEventListener("click", () => {
    if (!v.videoWidth) return;
    const c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight; c.getContext("2d").drawImage(v, 0, 0);
    c.toBlob(bl => { if (!bl) return; n++; add([new File([bl], `camera-${Date.now()}.jpg`, { type: "image/jpeg" })]); $("#hrSnapN", b).textContent = "✓ " + n; }, "image/jpeg", 0.9);
  });
  $("#hrSnapDone", b).addEventListener("click", () => dlg.close());
}
// Offline OCR in the browser (Tesseract.js, files in /ocr). Nothing leaves the device for this step.
let hrTess = null;
function hrLoadTess() {
  if (window.Tesseract) return Promise.resolve();
  return hrTess = hrTess || new Promise((res, rej) => { const sc = document.createElement("script"); sc.src = "/ocr/tesseract.min.js"; sc.onload = res; sc.onerror = () => { hrTess = null; rej(new Error("ocr")); }; document.head.appendChild(sc); });
}
async function hrOcr(files, onProgress) {
  const imgs = files.filter(f => f.type.startsWith("image/"));
  if (!imgs.length) return "";
  await hrLoadTess();
  let cur = 0;
  const w = await Tesseract.createWorker("eng", 1, { workerPath: "/ocr/worker.min.js", corePath: "/ocr/", langPath: "/ocr", workerBlobURL: false, gzip: true,
    logger: m => { if (m.status === "recognizing text") onProgress(cur, imgs.length, m.progress); else if (cur === 0) onProgress(0, imgs.length, 0); } });
  const out = [];
  try { for (; cur < imgs.length; cur++) { onProgress(cur, imgs.length, 0); const r = await w.recognize(imgs[cur]); out.push(r.data.text || ""); } }
  finally { await w.terminate(); }
  return out.join("\n").trim();
}
function hrSend(url, fd, onProgress) {
  return new Promise((res, rej) => {
    const x = new XMLHttpRequest(); x.open("POST", url); x.setRequestHeader("X-SP-Request", "1");
    x.upload.onprogress = ev => ev.lengthComputable && onProgress && onProgress(ev.loaded / ev.total);
    x.onerror = () => rej(new Error(ht("Upload failed. Check the internet connection and try again.")));
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch (er) {}
      if (x.status === 413) return rej(new Error(ht("The file is too large. Take a photo instead, or upload a smaller PDF.")));
      let msg = d && d.detail; if (Array.isArray(msg)) msg = msg.map(y => y.msg).join(" ");
      x.status < 300 ? res(d) : rej(Object.assign(new Error(ht(msg || t("err_generic"))), { status: x.status })); };
    x.send(fd);
  });
}
// Prepare chosen files: shrink photos, check sizes, read photo text. Shows progress in `bar` / `note`.
async function hrPrepare(files, bar, note) {
  const mb = (HR.status && HR.status.max_upload_mb) || 4, ready = [];
  for (const f of files) { const s = await hrShrink(f); if (s.size > mb * 1048576) throw new Error(ht("The file is too large. Take a photo instead, or upload a smaller PDF.") + " (" + f.name + ")"); ready.push(s); }
  let text = "";
  if (ready.some(f => f.type.startsWith("image/"))) {
    bar.hidden = false;
    try { text = await hrOcr(ready, (i, n, p) => { note.textContent = ht("Reading photo {0} of {1}…", i + 1, n); bar.firstElementChild.style.width = Math.round((i + p) / n * 100) + "%"; }); }
    catch (e) { text = ""; note.textContent = ht("Photo reading isn't available in this browser. The photos will still be saved."); }
  }
  return { files: ready, text };
}
async function hrUploadRest(rid, files, bar, note, read) {  // one file per request: stays under the hosting upload limit
  for (let i = 0; i < files.length; i++) {
    note.textContent = ht("Uploading {0} of {1}…", i + 2, files.length + 1);
    const fd = new FormData(); fd.append("files", files[i], files[i].name || "upload"); if (read) fd.append("ocr", "1");
    await hrSend(`/api/hrm/reports/${rid}/files`, fd, p => bar.firstElementChild.style.width = Math.round(p * 100) + "%");
  }
}
async function hrAdd(box, alive) {
  const samples = await api("/api/hrm/samples").catch(() => []); if (!alive()) return;
  const m = hrCur(), mb = (HR.status && HR.status.max_upload_mb) || 4, today = new Date().toISOString().slice(0, 10);
  box.innerHTML = `${hrBar("add")}<form id="hrF" class="card">
    <p class="muted">${esc(ht("Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted."))}</p>
    <div class="g2"><div><label for="hrM">${esc(ht("Whose report is this?"))}</label><select id="hrM" name="member_id">${HR.members.map(x => `<option value="${x.id}"${x.id === (m && m.id) ? " selected" : ""}>${esc(x.is_self ? ht("Me") + " (" + x.name + ")" : x.name + " – " + ht(x.relation))}</option>`).join("")}</select></div>
      <div><label for="hrD">${esc(ht("Report date"))}</label><input id="hrD" type="date" name="report_date" max="${today}"><small class="muted">${esc(ht("Leave empty to read it from the report"))}</small></div></div>
    <label for="hrT">${esc(ht("Title (optional)"))}</label><input id="hrT" name="title" maxlength="120">
    <label>${esc(ht("Photos and files"))}</label><div id="hrPick"></div>
    <small class="muted">${esc(ht("Photos are read on this device. Nothing is sent anywhere until you press the button."))} ${esc(ht("Maximum file size"))}: ${mb} MB</small>
    <label for="hrX">${esc(ht("…or paste the report text"))}</label><textarea id="hrX" name="text" rows="6" maxlength="60000" placeholder="Haemoglobin 11.2 g/dL  13.0 - 17.0"></textarea>
    ${samples.length ? `<p class="mini"><label for="hrS">${esc(ht("Try a sample:"))}</label> <select id="hrS" style="width:auto"><option value="">${esc(ht("Choose…"))}</option>${samples.map((s, i) => `<option value="${i}">${esc(s.file.replace(".txt", "").replace(/_/g, " "))}</option>`).join("")}</select></p>` : ""}
    <div class="hr-prog" id="hrP" hidden><i></i></div><p class="muted" id="hrN" aria-live="polite"></p>
    <p class="mini"><button class="btn p" id="hrGo">${esc(ht("Explain this report"))}</button></p>
    <div class="msg" id="hrE" role="alert"></div></form>`;
  hrWire(box, alive);
  const pick = hrPicker($("#hrPick", box));
  $("#hrS", box)?.addEventListener("change", e => { if (e.target.value !== "") $("#hrX", box).value = samples[+e.target.value].text; });
  $("#hrF", box).addEventListener("submit", async e => {
    e.preventDefault(); const err = $("#hrE", box), btn = $("#hrGo", box), bar = $("#hrP", box), note = $("#hrN", box); err.className = "msg";
    const chosen = pick.items();
    if (!chosen.length && $("#hrX", box).value.trim().length < 15) return say(err, false, esc(ht("Paste the report text, or upload the report as a PDF or photo.")));
    await busy(btn, async () => {
      try {
        const { files, text } = await hrPrepare(chosen, bar, note); if (!alive()) return;
        const fd = new FormData();
        fd.append("member_id", $("#hrM", box).value); fd.append("report_date", $("#hrD", box).value); fd.append("title", $("#hrT", box).value.trim());
        fd.append("text", [$("#hrX", box).value, text].filter(Boolean).join("\n")); if (text) fd.append("ocr", "1");
        if (files[0]) fd.append("files", files[0], files[0].name || "upload");
        bar.hidden = false; note.textContent = files.length > 1 ? ht("Uploading {0} of {1}…", 1, files.length) : ht("Reading your report…");
        const r = await hrSend("/api/hrm/reports", fd, p => bar.firstElementChild.style.width = Math.round(p * 100) + "%");
        await hrUploadRest(r.id, files.slice(1), bar, note, !!text);
        pick.clear(); HR.member = +$("#hrM", box).value;
        toast(ht(r.report_type === "unknown" ? "The photos are saved, but no test values could be read from them. Type the values in the text box, add a clearer photo, or upload the lab's PDF." : "Report saved and explained."), r.report_type === "unknown");
        hrGo(box, alive, "report", r.id);
      } catch (ex) { bar.hidden = true; note.textContent = ""; if (ex.status === 423) return hrLock(box, alive); say(err, false, esc(ex.message)); }
    });
  });
}
// Photos and files kept with a saved report: view, remove, add more at any time.
function hrGallery(el, r, reload) {
  const isImg = f => (f.mime || "").startsWith("image/");
  const src = f => `/api/hrm/reports/${r.id}/files/${f.id}`;
  el.innerHTML = `<h3>${esc(ht("Photos and files"))} (${r.files.length})</h3>
    <div class="hr-thumbs">${r.files.map(f => `<figure class="hr-thumb">${isImg(f) ? `<a href="${src(f)}" target="_blank" rel="noopener"><img src="${src(f)}" alt="" loading="lazy"></a>` : `<a class="doc" href="${src(f)}?download=1">${esc((f.mime.split("/")[1] || "file").toUpperCase())}</a>`}
      <figcaption>${hrDate(new Date(f.created_at * 1000).toISOString().slice(0, 10))}</figcaption><button type="button" class="x" data-f="${f.id}" aria-label="${esc(ht("Remove"))}">✕</button></figure>`).join("") || `<p class="muted">${esc(ht("No photos or files yet."))}</p>`}</div>
    <details class="hr-addmore"><summary class="btn o sm">+ ${esc(ht("Add photos"))}</summary><div class="hr-addp"></div>
      <div class="hr-prog" hidden><i></i></div><p class="muted hr-n" aria-live="polite"></p><p><button type="button" class="btn p sm hr-save" disabled>${esc(ht("Save photos"))}</button></p></details>`;
  $$(".x[data-f]", el).forEach(b => b.addEventListener("click", async () => {
    if (!confirm(ht("Remove this photo?"))) return;
    try { await api(`/api/hrm/reports/${r.id}/files/${b.dataset.f}`, { method: "DELETE" }); toast(ht("Removed.")); reload(); } catch (e) { toast(e.message, true); }
  }));
  const save = $(".hr-save", el), bar = $(".hr-prog", el), note = $(".hr-n", el);
  const pick = hrPicker($(".hr-addp", el), n => save.disabled = !n);
  save.addEventListener("click", () => busy(save, async () => {
    try {
      const { files, text } = await hrPrepare(pick.items(), bar, note);
      let again = false;
      for (let i = 0; i < files.length; i++) {
        note.textContent = ht("Uploading {0} of {1}…", i + 1, files.length);
        const fd = new FormData(); fd.append("files", files[i], files[i].name || "upload");
        if (text) fd.append("ocr", "1");
        if (i === 0 && text) fd.append("text", text);
        const d = await hrSend(`/api/hrm/reports/${r.id}/files`, fd, p => bar.firstElementChild.style.width = Math.round(p * 100) + "%");
        again = again || d.reanalysed;
      }
      pick.clear(); toast(ht(again ? "Photos added. The report was explained again." : "Photos added.")); reload();
    } catch (e) { bar.hidden = true; note.textContent = ""; toast(e.message, true); }
  }));
}

function hrLine(e, lab, prev) {
  const L = hrLevel(e.level); let extra = "";
  if (lab && lab.value != null && (lab.low != null || lab.high != null)) {
    const lo = lab.low ?? 0, hi = lab.high ?? (lo * 2 || lab.value * 1.5);
    const min = Math.min(lo * 0.6, lab.value * 0.9), max = Math.max(hi * 1.3, lab.value * 1.1), pct = x => Math.max(0, Math.min(100, (x - min) / ((max - min) || 1) * 100));
    extra = `<div class="hr-range" aria-hidden="true"><div class="trk"><div class="nb" style="left:${pct(lo)}%;width:${pct(hi) - pct(lo)}%"></div><div class="dt l${L[1]}" style="left:${pct(lab.value)}%"></div></div>
      <div class="lb"><span>${esc(ht("Low"))}</span><span>${esc(ht("Normal range"))}</span><span>${esc(ht("High"))}</span></div></div>`;
    if (prev) extra += `<div class="hr-delta">${hrDelta(lab, prev)}</div>`;
  }
  return `<div class="hr-line l${L[1]}"><div class="src">${esc(e.source || "")}</div><div>${esc(e.text)}</div>${extra}</div>`;
}
async function hrReport(box, alive) {
  const r = await api(`/api/hrm/reports/${HR.rid}?lang=${encodeURIComponent(LANG)}`); if (!alive()) return;
  const res = r.result, tr = r.translated, m = HR.members.find(x => x.id === r.member_id), L = hrLevel(res.overall_level), known = res.report_type !== "unknown";
  HR.member = r.member_id;
  const labs = Object.fromEntries((res.labs || []).map(l => [l.key, l]));
  const lines = res.explanation.map((e, i) => ({ ...e, text: tr.explanation[i] || e.plain })).sort((a, b) => b.level - a.level);
  const imp = res.impression.map((e, i) => ({ ...e, text: tr.impression[i] || e.plain }));
  box.innerHTML = `${hrBar("")}<div class="card">
    <p><button type="button" class="btn o sm" data-v="list">← ${esc(ht("All reports"))}</button></p>
    <h2>${esc(ht(r.title))}</h2><p class="muted">${esc(hrWho(m))} · ${hrDate(r.report_date)}${res.modality ? " · " + esc(res.modality) : ""}</p>
    <div class="hr-verdict l${known ? L[1] : "w"}">${known ? `<p>${pill(L[1], ht(L[0]))}</p>` : ""}<p class="big">${esc(known ? tr.headline : ht(res.headline))}</p><button type="button" class="btn o sm" id="hrSay">🔊 ${esc(ht("Listen"))}</button></div>
    ${tr.critical.length ? `<div class="msg show b"><b>${esc(ht("Please act on this"))}</b><ul>${tr.critical.map(c => `<li>${esc(c)}</li>`).join("")}</ul></div>` : ""}
    ${imp.length ? `<h3>${esc(ht("Doctor's conclusion"))}</h3>${imp.map(e => hrLine(e)).join("")}` : ""}
    ${lines.length ? `<h3>${esc(ht(res.labs.length && !imp.length ? "Your results, line by line" : "Everything in the report"))}</h3>
    ${lines.map(e => hrLine(e, labs[e.lab], r.previous[e.lab])).join("")}` : ""}
    <div id="hrGal" class="hr-gal"></div>
    ${known ? `<h3>${esc(ht("What you can do"))}</h3>
    <div class="g2"><div class="card soft"><b>${esc(ht("Suggestions"))}</b><ul>${tr.tips.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
      <div class="card soft"><b>${esc(ht("Who to show this to"))}</b>${res.suggestions.doctors.length ? `<ul>${res.suggestions.doctors.map(d => `<li>${esc(ht(d))}</li>`).join("")}</ul>` : `<p>${esc(ht("Your family doctor at the next routine visit."))}</p>`}
        <p class="muted"><small>${esc(ht("These are general suggestions, not a diagnosis or prescription."))}</small></p></div></div>` : ""}
    ${r.retest.length ? `<div class="card soft mt"><b>🔔 ${esc(ht("Remind me to repeat these tests"))}</b>
      <p class="muted"><small>${esc(ht("Values outside the normal range are usually re-checked after a few weeks or months. Your doctor decides the exact timing."))}</small></p>
      ${r.retest.map(x => `<div class="li"><span><b>${esc(ht(x.name))}</b> · ${esc(ht("around"))} ${hrDate(x.date)}</span><button type="button" class="btn o sm" data-rt="${esc(x.name)}" data-date="${x.date}">🔔 ${esc(ht("Remind me"))}</button></div>`).join("")}</div>` : ""}
    ${hrDisclaimer()}
    <p class="mini"><button type="button" class="btn p sm" data-v="ask">${esc(ht("Ask about this report"))}</button>
      <button type="button" class="btn o sm" id="hrPrint">${esc(t("print"))}</button>
      <button type="button" class="btn bad sm" id="hrDel">${esc(ht("Delete report"))}</button></p></div>`;
  HR.askRid = r.id;
  hrWire(box, alive);
  hrGallery($("#hrGal", box), r, () => { if (alive()) hrShow(box, alive); });
  $("#hrPrint", box).addEventListener("click", () => window.print());
  $$("[data-rt]", box).forEach(b => b.addEventListener("click", () => busy(b, async () => {
    try { const x = await api("/api/hrm/reminders", { method: "POST", body: { member_id: r.member_id, kind: "test", title: b.dataset.rt, date: b.dataset.date, time: "09:00", channel: await hrDefChannel(r.member_id) } });
      b.textContent = "✓ " + ht("Reminder set for") + " " + hrWhen(x.due_at); b.disabled = true; hrAskNotify(); }
    catch (e) { toast(e.message, true); } })));
  $("#hrSay", box).addEventListener("click", () => hrSpeak([tr.headline, ...tr.critical, ...imp.map(x => x.text), ...lines.filter(l => l.level > 0).map(l => l.text)].join(". ")));
  $("#hrDel", box).addEventListener("click", async () => {
    if (!confirm(ht("Delete this report permanently?"))) return;
    try { await api(`/api/hrm/reports/${r.id}`, { method: "DELETE" }); toast(ht("Report deleted.")); hrGo(box, alive, "list"); } catch (e) { toast(e.message, true); }
  });
}
function hrSpeak(text) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const code = ((HR.status && HR.status.languages) || []).find(l => l.code === LANG);
  u.lang = (code && code.speech) || "en-IN"; speechSynthesis.speak(u);
}

async function hrTrends(box, alive) {
  const m = hrCur(), d = await api("/api/hrm/trends?member_id=" + m.id); if (!alive()) return;
  const keys = Object.keys(d);
  const spark = pts => { if (pts.length < 2) return ""; const vs = pts.map(p => p.value), lo = Math.min(...vs), hi = Math.max(...vs), w = 120, h = 30;
    const xy = pts.map((p, i) => `${(i / (pts.length - 1) * w).toFixed(1)},${(h - 3 - (hi === lo ? 0.5 : (p.value - lo) / (hi - lo)) * (h - 6)).toFixed(1)}`).join(" ");
    return `<svg class="hr-spark" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline points="${xy}" fill="none" stroke="currentColor" stroke-width="2"/></svg>`; };
  box.innerHTML = `${hrBar("trends")}${hrPeople()}<div class="card"><h3>${esc(ht("How my results are changing"))}</h3>
    ${keys.length ? `<div class="tblwrap"><table><thead><tr><th>${esc(ht("Test"))}</th><th>${esc(ht("Latest"))}</th><th>${esc(ht("Trend"))}</th><th>${esc(ht("Date"))}</th></tr></thead><tbody>${keys.map(k => { const s = d[k], p = s.points, last = p[p.length - 1];
      return `<tr><td><b>${esc(ht(s.name))}</b></td><td>${pill(last.status === "normal" ? "ok" : "w", num(last.value) + " " + (s.unit || ""))}</td><td>${spark(p)}<br><small class="muted">${p.map(x => num(x.value)).join(" → ")}</small></td><td>${hrDate(last.date)}</td></tr>`; }).join("")}</tbody></table></div>`
      : empty(ht("No test results to compare yet"))}</div>`;
  hrWire(box, alive);
}

async function hrAsk(box, alive) {
  const m = hrCur(), reps = await api("/api/hrm/reports?member_id=" + m.id); if (!alive()) return;
  if (!reps.some(r => r.id === HR.askRid)) HR.askRid = null;
  const key = m.id + ":" + (HR.askRid || ""), log = (HR.chat[key] = HR.chat[key] || []);
  const sugg = ["Explain my latest blood test.", "Is this report serious?", "Compare my previous and current reports.", "What questions should I ask my doctor?", "What should I eat?", "Which doctor should I see?"];
  box.innerHTML = `${hrBar("ask")}${hrPeople()}<div class="card">
    <label for="hrR">${esc(ht("Report"))}</label><select id="hrR">${reps.length ? `<option value="">${esc(ht("Latest report"))}</option>` + reps.map(r => `<option value="${r.id}"${r.id === HR.askRid ? " selected" : ""}>${esc(ht(r.title))} · ${hrDate(r.report_date)}</option>`).join("") : `<option value="">${esc(ht("No reports yet"))}</option>`}</select>
    <div class="hr-chips">${sugg.map(s => `<button type="button" class="chip" data-q="${esc(s)}">${esc(ht(s))}</button>`).join("")}</div>
    <div class="hr-chat" id="hrMsgs" aria-live="polite"></div>
    <form id="hrQf" class="hr-comp"><input id="hrQ" maxlength="1000" autocomplete="off" placeholder="${esc(ht("Ask anything about this report…"))}" aria-label="${esc(ht("Ask anything about this report…"))}"><button class="btn p">${esc(ht("Send"))}</button></form>
    ${hrDisclaimer()}</div>`;
  hrWire(box, alive);
  const msgs = $("#hrMsgs", box);
  const draw = () => { msgs.innerHTML = (log.length ? log : [{ role: "bot", text: ht("Hello! I've read this report. Ask me what any word or value means, what to eat, or which doctor to see.") }])
    .map(x => `<div class="hr-msg ${x.role}">${esc(x.text)}</div>`).join(""); msgs.scrollTop = msgs.scrollHeight; };
  draw();
  const send = async (text, shown) => {
    text = (text || "").trim(); if (!text) return;
    log.push({ role: "user", text: shown || text }); draw(); $("#hrQ", box).value = "";
    try { const r = await api("/api/hrm/chat", { method: "POST", body: { member_id: m.id, report_id: +$("#hrR", box).value || null, message: text, lang: LANG, history: log.slice(-7, -1) } });
      if (!alive()) return; log.push({ role: "bot", text: r.answer }); draw(); }
    catch (e) { log.pop(); draw(); toast(e.message, true); }
  };
  $("#hrQf", box).addEventListener("submit", e => { e.preventDefault(); send($("#hrQ", box).value); });
  $$("[data-q]", box).forEach(b => b.addEventListener("click", () => send(b.dataset.q, b.textContent)));
}

const HR_REL = ["Mother", "Father", "Wife", "Husband", "Son", "Daughter", "Grandmother", "Grandfather", "Sister", "Brother", "Other"];
// Add a family member, or edit one (m). The phone number is used for that person's WhatsApp/SMS reminders.
function hrMemberDlg(box, alive, m) {
  const self = m && m.is_self, rels = m && !self && !HR_REL.includes(m.relation) ? [m.relation, ...HR_REL] : HR_REL;
  const b = openDlg(ht(m ? "Edit family member" : "Add a family member"), `<form id="hrMf"><label for="hmN">${esc(ht("Name"))}</label><input id="hmN" maxlength="80" required value="${esc(m ? m.name : "")}">
    <div class="g3">${self ? "" : `<div><label for="hmR">${esc(ht("Relation"))}</label><select id="hmR">${rels.map(x => `<option value="${esc(x)}"${m && m.relation === x ? " selected" : ""}>${esc(ht(x))}</option>`).join("")}</select></div>`}
      <div><label for="hmA">${esc(ht("Age"))}</label><input id="hmA" type="number" min="0" max="120" inputmode="numeric" value="${m && m.age != null ? m.age : ""}"></div>
      <div><label for="hmG">${esc(ht("Gender"))}</label><select id="hmG">${[["F", "Female"], ["M", "Male"], ["O", "Other"]].map(([v, l]) => `<option value="${v}"${m && m.gender === v ? " selected" : ""}>${esc(ht(l))}</option>`).join("")}</select></div></div>
    <label for="hmP">${esc(ht("Mobile number for WhatsApp/SMS reminders (optional)"))}</label><input id="hmP" type="tel" inputmode="tel" maxlength="20" placeholder="${esc(m && m.phone ? m.phone : "98765 43210")}">
    <small class="muted">${esc(ht("Age and gender set the right normal ranges when a report does not print them."))}</small>
    <p class="mt"><button class="btn p">${esc(ht(m ? "Save" : "Add"))}</button></p><div class="msg" id="hmE"></div></form>`);
  $("#hrMf", b).addEventListener("submit", async e => {
    e.preventDefault();
    const age = $("#hmA", b).value, phone = $("#hmP", b).value.trim();
    if (age !== "" && (+age < 0 || +age > 120)) return say($("#hmE", b), false, esc(ht("Enter an age between 0 and 120.")));
    try {
      const body = { name: $("#hmN", b).value.trim(), relation: self ? "Self" : $("#hmR", b).value, age: age === "" ? null : +age, gender: $("#hmG", b).value };
      let id = m && m.id;
      if (m) await api("/api/hrm/members/" + m.id, { method: "PUT", body }); else id = (await api("/api/hrm/members", { method: "POST", body })).id;
      if (phone) await api("/api/hrm/care/phone", { method: "PUT", body: { member_id: id, phone } });
      HR.members = await api("/api/hrm/members"); HR.member = id || HR.member; HR.care = null;
      toast(ht(m ? "Saved." : "Family member added.")); dlg.close(); if (alive()) hrShow(box, alive);
    } catch (err) { say($("#hmE", b), false, esc(err.message)); }
  });
}
async function hrFamilyDlg(box, alive) {
  const st = await hrCareSettings().catch(() => ({ phones: [] }));
  const ph = id => (st.phones.find(p => p.member_id === id) || {}).phone;
  const b = openDlg(ht("Family Health Profiles"), `<div>${HR.members.map(m => `<div class="li"><span><b>${esc(hrWho(m))}</b> ${m.is_self ? "" : `<small>${esc(ht(m.relation))}</small>`}<br>
      <small class="muted">${[m.age != null ? ht("Age") + " " + m.age : "", m.gender ? ht({ F: "Female", M: "Male", O: "Other" }[m.gender] || "") : "", ph(m.id) || "", (m.report_count || 0) + " " + ht("reports")].filter(Boolean).map(esc).join(" · ")}</small></span>
      <span class="hr-acts"><button type="button" class="btn o sm" data-ed="${m.id}">✎ ${esc(ht("Edit"))}</button>${m.is_self ? "" : `<button type="button" class="btn bad sm" data-rm="${m.id}">${esc(ht("Remove"))}</button>`}</span></div>`).join("")}</div>
    <p class="mt"><button type="button" class="btn p sm" id="hfAdd">+ ${esc(ht("Add a family member"))}</button></p>`, true);
  $("#hfAdd", b).addEventListener("click", () => hrMemberDlg(box, alive));
  $$("[data-ed]", b).forEach(x => x.addEventListener("click", () => hrMemberDlg(box, alive, { ...HR.members.find(m => m.id === +x.dataset.ed), phone: ph(+x.dataset.ed) })));
  $$("[data-rm]", b).forEach(x => x.addEventListener("click", async () => {
    const m = HR.members.find(y => y.id === +x.dataset.rm);
    if (!confirm(ht("Remove {0} and all their reports and reminders?", m.name))) return;
    try { await api("/api/hrm/members/" + m.id, { method: "DELETE" }); HR.members = await api("/api/hrm/members"); if (HR.member === m.id) HR.member = null; HR.care = null;
      toast(ht("Family member removed.")); dlg.close(); if (alive()) hrShow(box, alive); } catch (e) { toast(e.message, true); }
  }));
}

function hrLock(box, alive) {
  box.innerHTML = `<form class="card" id="hrLk" style="max-width:420px"><h3>🔒 ${esc(ht("Health PIN"))}</h3><p>${esc(ht("Enter your Health PIN to open your reports."))}</p>
    <input id="hrPin" type="password" inputmode="numeric" autocomplete="off" maxlength="12" aria-label="${esc(ht("Health PIN"))}"><p class="mt"><button class="btn p">${esc(ht("Unlock"))}</button></p><div class="msg" id="hrLe"></div></form>`;
  $("#hrLk", box).addEventListener("submit", async e => {
    e.preventDefault();
    try { await api("/api/hrm/unlock", { method: "POST", body: { pin: $("#hrPin", box).value } }); render(); }
    catch (err) { say($("#hrLe", box), false, esc(err.message)); }
  });
}

// ---- comparing reports: earlier vs later value, the difference, and whether it moved toward normal
function hrVerdict(cur, prev, lo, hi) {
  const d = cur.value - prev.value;
  if (d === 0) return ["Same", "w"];
  if (cur.status === "normal" && prev.status === "normal") return ["Still normal", "ok"];
  const mid = lo != null && hi != null ? (lo + hi) / 2 : lo != null ? lo * 1.25 : hi != null ? hi * 0.75 : null;
  const better = (cur.status === "normal" && prev.status !== "normal") || (mid != null && Math.abs(cur.value - mid) < Math.abs(prev.value - mid));
  return better ? ["Better", "ok"] : ["Worse", "b"];
}
function hrDelta(lab, prev) {
  const d = lab.value - prev.value, [v] = hrVerdict(lab, prev, lab.low, lab.high);
  const head = d === 0 ? ht("Same as {0} on {1}", num(prev.value), hrDate(prev.date)) : ht(d > 0 ? "Up from {0} on {1}" : "Down from {0} on {1}", num(prev.value), hrDate(prev.date));
  return `${d > 0 ? "▲" : d < 0 ? "▼" : "●"} ${esc(head)}: <b>${esc(ht(v))}</b>`;
}
async function hrCompare(box, alive) {
  const m = hrCur();
  const [reps, tr] = await Promise.all([api("/api/hrm/reports?member_id=" + m.id), api("/api/hrm/trends?member_id=" + m.id)]); if (!alive()) return;
  const withLabs = reps.filter(r => Object.values(tr).some(s => s.points.some(p => p.report_id === r.id)));
  const opt = (sel) => withLabs.map(r => `<option value="${r.id}"${r.id === sel ? " selected" : ""}>${esc(ht(r.title))} · ${hrDate(r.report_date)}</option>`).join("");
  if (!HR.cmp || !withLabs.some(r => r.id === HR.cmp[0]) || !withLabs.some(r => r.id === HR.cmp[1])) HR.cmp = withLabs.length > 1 ? [withLabs[1].id, withLabs[0].id] : null;
  let body;
  if (!HR.cmp) body = `<div class="card">${empty(ht("Add blood test reports for {0}. With two or more, you'll see how each value is changing.", hrWho(m)))}<button type="button" class="btn p" data-v="add">${esc(ht("Upload Medical Report"))}</button></div>`;
  else {
    const [a, b] = HR.cmp, ra = withLabs.find(r => r.id === a), rb = withLabs.find(r => r.id === b);
    const rows = Object.entries(tr).map(([k, s]) => ({ k, s, pa: s.points.find(p => p.report_id === a), pb: s.points.find(p => p.report_id === b) })).filter(x => x.pa || x.pb);
    const range = p => p && (p.low != null || p.high != null) ? (p.low != null && p.high != null ? `${num(p.low)}–${num(p.high)}` : p.low != null ? "≥ " + num(p.low) : "≤ " + num(p.high)) : "–";
    const cell = p => p ? pill(p.status === "normal" ? "ok" : "w", num(p.value)) : "–";
    body = `<div class="card"><div class="g2"><div><label for="hrCa">${esc(ht("Earlier report"))}</label><select id="hrCa">${opt(a)}</select></div><div><label for="hrCb">${esc(ht("Later report"))}</label><select id="hrCb">${opt(b)}</select></div></div>
      <div class="tblwrap mt"><table class="hr-cmp"><thead><tr><th>${esc(ht("Test"))}</th><th>${esc(hrDate(ra.report_date))}</th><th>${esc(hrDate(rb.report_date))}</th><th>${esc(ht("Change"))}</th><th>${esc(ht("Normal range"))}</th></tr></thead><tbody>
      ${rows.map(({ s, pa, pb }) => { let ch = "–";
        if (pa && pb) { const d = pb.value - pa.value, [v, c] = hrVerdict(pb, pa, pb.low, pb.high), pct = pa.value ? Math.round(d / pa.value * 100) : 0;
          ch = `${d > 0 ? "▲ +" : d < 0 ? "▼ " : "● "}${num(d)}${pct ? ` (${pct > 0 ? "+" : ""}${pct}%)` : ""} ${pill(c, ht(v))}`; }
        return `<tr><td><b>${esc(ht(s.name))}</b><br><small class="muted">${esc(s.unit || "")}</small></td><td>${cell(pa)}</td><td>${cell(pb)}</td><td>${ch}</td><td><small>${range(pb || pa)}</small></td></tr>`; }).join("")}
      </tbody></table></div>${hrDisclaimer()}</div>`;
  }
  box.innerHTML = `${hrBar("compare")}${hrPeople()}${body}`;
  hrWire(box, alive);
  const ca = $("#hrCa", box), cb = $("#hrCb", box);
  if (ca) [ca, cb].forEach(x => x.addEventListener("change", () => { HR.cmp = [+ca.value, +cb.value]; hrShow(box, alive); }));
}

// ---- reminders: medicines, repeat tests, appointments; WhatsApp / SMS / calendar / on-screen notifications
async function hrCareSettings(fresh) { if (!HR.care || fresh) HR.care = await api("/api/hrm/care/settings"); return HR.care; }
async function hrDefChannel(memberId) {
  const st = await hrCareSettings().catch(() => null);
  return st && st.channels.whatsapp && !st.offline && (st.phones.find(p => p.member_id === memberId) || {}).phone ? "whatsapp" : "app";
}
const hrWhen = iso => { const d = new Date((iso.length === 16 ? iso + ":00" : iso) + "+05:30"); return isNaN(d) ? iso : fDT(d.getTime() / 1000); };
const hrToday = (plus = 0) => { const d = new Date(Date.now() + 19800e3 + plus * 864e5); return d.toISOString().slice(0, 10); };
const HR_KIND = { appointment: "Appointment", medicine: "Medicine", test: "Repeat test", custom: "Reminder" };
const HR_CH = { app: "On screen", whatsapp: "WhatsApp", sms: "SMS" };
const HR_REP = { none: "Once", daily: "Every day", weekly: "Every week", monthly: "Every month" };
const hrClean = s => String(s || "").replace(/^(Health )?ReportMate[^:：]*[:：]\s*/, "");
const hrWa = (phone, text) => `https://wa.me/${phone ? phone.replace(/\D/g, "") : ""}?text=${encodeURIComponent(text)}`;
const hrSms = (phone, text) => `sms:${phone || ""}${/iPhone|iPad|Macintosh/.test(navigator.userAgent) ? "&" : "?"}body=${encodeURIComponent(text)}`;
function hrAskNotify() { try { if ("Notification" in window && Notification.permission === "default") Notification.requestPermission().catch(() => {}); } catch (e) {} }
function hrChannelPicker(st, memberId) {
  const auto = st.channels.whatsapp || st.channels.sms, has = (st.phones.find(p => p.member_id === memberId) || {}).phone;
  const opts = [["app", "On screen", true], ["whatsapp", "WhatsApp", st.channels.whatsapp && !st.offline], ["sms", "SMS", st.channels.sms && !st.offline]];
  const def = st.channels.whatsapp && !st.offline && has ? "whatsapp" : "app";
  return `<fieldset class="hr-seg"><legend>${esc(ht("Send reminder by"))}</legend>${opts.map(([v, l, ok]) => `<label class="${ok ? "" : "off"}"><input type="radio" name="channel" value="${v}"${v === def ? " checked" : ""}${ok ? "" : " disabled"}> ${esc(ht(l))}</label>`).join("")}</fieldset>
    ${auto ? "" : `<p class="muted"><small>${esc(ht("Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons."))}</small></p>`}`;
}
function hrRemRow(r) {
  const st = { sent: pill("ok", ht("Sent")), failed: pill("b", ht("Failed")), missed: pill("w", ht("Missed")), cancelled: pill("w", ht("Cancelled")) }[r.status] || "";
  const text = hrClean(r.preview), who = HR.members.find(m => m.id === r.member_id);
  return `<div class="hr-rem k-${r.kind}"><div><span class="hr-kind">${esc(ht(HR_KIND[r.kind] || "Reminder"))}</span> ${st}
      <div class="hr-rtext">${esc(text)}</div>
      <small class="muted">${esc(hrWho(who))} · ${r.status === "pending" ? esc(ht("Next:")) + " " : ""}${esc(hrWhen(r.due_at))} · ${esc(ht(HR_REP[r.repeat] || "Once"))}${r.until ? " → " + hrDate(r.until) : ""} · ${esc(ht(HR_CH[r.channel] || r.channel))}</small>
      ${r.error ? `<div class="msg show b"><small>${esc(r.error)}</small></div>` : ""}</div>
    <div class="hr-acts">${r.status === "pending" ? `<a class="btn o sm" href="/api/hrm/reminders/${r.id}/ics" download>📅 ${esc(ht("Calendar"))}</a>
      <a class="btn o sm" href="${hrWa(r.phone, text)}" target="_blank" rel="noopener">${esc(ht("WhatsApp"))}</a>
      <a class="btn o sm" href="${hrSms(r.phone, text)}">${esc(ht("SMS"))}</a>
      ${r.channel !== "app" ? `<button type="button" class="btn o sm" data-rsend="${r.id}">${esc(ht("Send now"))}</button>` : ""}` : ""}
      <button type="button" class="btn bad sm" data-rdel="${r.id}" aria-label="${esc(ht("Delete"))}">✕</button></div></div>`;
}
function hrApptCard(a) {
  const d = new Date(a.starts_at + ":00+05:30"), who = HR.members.find(m => m.id === a.member_id);
  const q = encodeURIComponent([a.hospital, a.address].filter(Boolean).join(", ") || (a.specialty || "doctor") + " near me");
  const share = `${ht("Appointment")}: ${a.doctor || a.specialty}${a.specialty && a.doctor ? " (" + a.specialty + ")" : ""}, ${hrWhen(a.starts_at)}${a.hospital ? ", " + a.hospital : ""}`;
  return `<div class="hr-appt ${a.status}"><div class="hr-date"><b>${d.getDate()}</b><span>${esc(new Intl.DateTimeFormat(loc(), { month: "short", timeZone: TZ }).format(d))}</span><small>${esc(fTime(d.getTime() / 1000))}</small></div>
    <div><b>${esc(a.doctor || ht(a.specialty))}</b><br><small class="muted">${[a.doctor && a.specialty ? ht(a.specialty) : "", a.hospital].filter(Boolean).map(esc).join(" · ")}</small><br><small>${esc(hrWho(who))}</small>
      ${a.status !== "upcoming" ? " " + pill(a.status === "done" ? "ok" : "w", ht(a.status === "done" ? "Done" : "Cancelled")) : ""}${a.notes ? `<p class="muted"><small>${esc(a.notes)}</small></p>` : ""}
      <div class="hr-acts mt">${a.status === "upcoming" ? `<a class="btn o sm" href="/api/hrm/appointments/${a.id}/ics" download>📅 ${esc(ht("Add to calendar"))}</a>
        <a class="btn o sm" target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query=${q}">${esc(ht("Directions"))}</a>
        ${a.doctor_phone ? `<a class="btn o sm" href="tel:${esc(a.doctor_phone.replace(/[^\d+]/g, ""))}">${esc(ht("Call"))}</a>` : ""}
        <a class="btn o sm" target="_blank" rel="noopener" href="${hrWa("", share)}">${esc(ht("Share on WhatsApp"))}</a>
        <button type="button" class="btn o sm" data-ap="done" data-id="${a.id}">${esc(ht("Mark done"))}</button>
        <button type="button" class="btn o sm" data-ap="cancelled" data-id="${a.id}">${esc(ht("Cancel"))}</button>`
        : `<button type="button" class="btn bad sm" data-ap="delete" data-id="${a.id}">${esc(ht("Delete"))}</button>`}</div></div></div>`;
}
async function hrCare(box, alive) {
  const m = hrCur(), q = "?member_id=" + m.id;
  const [st, rems, appts] = await Promise.all([hrCareSettings(true), api("/api/hrm/reminders" + q), api("/api/hrm/appointments" + q)]); if (!alive()) return;
  const now = Date.now();
  const pending = rems.filter(r => r.status === "pending" && r.kind !== "appointment").sort((a, b) => a.due_at.localeCompare(b.due_at));
  const apRem = rems.filter(r => r.status === "pending" && r.kind === "appointment");
  const recent = rems.filter(r => r.status !== "pending").slice(0, 10);
  const upcoming = appts.filter(a => a.status === "upcoming" && new Date(a.starts_at + ":00+05:30").getTime() > now - 3 * 3600e3);
  const past = appts.filter(a => !upcoming.includes(a)).reverse().slice(0, 10);
  const notif = "Notification" in window ? Notification.permission : "unsupported";
  const auto = st.channels.whatsapp || st.channels.sms;
  box.innerHTML = `${hrBar("care")}${hrPeople()}
    <div class="card"><div class="hr-head"><h3>💊 ${esc(ht("Medicine Reminders"))} · ${esc(ht("Repeat Test Reminders"))}</h3><button type="button" class="btn p sm" id="hrAddRem">+ ${esc(ht("Add reminder"))}</button></div>
      <p class="muted"><small>${esc(ht("Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses."))}</small></p>
      <div id="hrRemForm"></div>
      ${pending.length ? pending.map(hrRemRow).join("") : empty(ht("No medicine reminders yet. Add one with the button above."))}
      ${recent.length ? `<details class="mt"><summary>${esc(ht("Recently sent"))} (${recent.length})</summary>${recent.map(hrRemRow).join("")}</details>` : ""}</div>
    <div class="card mt"><div class="hr-head"><h3>🩺 ${esc(ht("Appointments"))}</h3><button type="button" class="btn p sm" id="hrAddAp">+ ${esc(ht("Book an appointment"))}</button></div>
      <p class="muted"><small>${esc(ht("Keep track of doctor visits. Reminders come 1 day and 2 hours before."))}</small></p>
      <div id="hrApForm"></div>
      ${upcoming.length ? upcoming.map(hrApptCard).join("") : empty(ht("No upcoming visits. Book one here, or tap Book next to a specialist on any report."))}
      ${apRem.length ? `<details class="mt"><summary>${esc(ht("Appointment reminders"))} (${apRem.length})</summary>${apRem.map(hrRemRow).join("")}</details>` : ""}
      ${past.length ? `<details class="mt"><summary>${esc(ht("Past and cancelled visits"))} (${past.length})</summary>${past.map(hrApptCard).join("")}</details>` : ""}</div>
    <div class="card mt"><h3>📱 ${esc(ht("WhatsApp & SMS"))}</h3>
      <p class="muted"><small>${esc(ht("Add the number each person's reminders should go to. Your own MeiKural Sabha mobile number is used if you leave yours empty."))}</small></p>
      ${auto ? "" : `<p class="msg show w"><small>${esc(ht("Automatic WhatsApp/SMS sending isn't switched on for this portal yet. Reminders appear on screen while the site is open, and Calendar puts an alarm on your phone. You can also send any reminder yourself with the WhatsApp or SMS buttons."))}</small></p>`}
      ${st.phones.map(p => `<form class="hr-phone" data-pm="${p.member_id}"><b>${esc(p.relation === "Self" ? ht("Me") : p.name)}</b><input name="phone" type="tel" inputmode="tel" maxlength="20" placeholder="${esc(p.phone || "98765 43210")}" aria-label="${esc(ht("Phone"))} ${esc(p.name)}">
        <button class="btn o sm">${esc(ht("Save"))}</button>${auto ? `<button type="button" class="btn o sm" data-test="${p.member_id}"${p.phone ? "" : " disabled"}>${esc(ht("Send test"))}</button>` : ""}</form>`).join("")}
      <p class="muted"><small>${esc(ht("Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results."))}</small></p>
      <p>${notif === "granted" ? `✓ ${esc(ht("Notifications are on for this device."))}` : notif === "default" ? `<button type="button" class="btn o sm" id="hrNotif">🔔 ${esc(ht("Turn on notifications"))}</button>` : ""}</p></div>
    ${hrDisclaimer()}`;
  hrWire(box, alive);
  $("#hrNotif", box)?.addEventListener("click", async () => { try { await Notification.requestPermission(); } catch (e) {} hrShow(box, alive); });
  $("#hrAddRem", box).addEventListener("click", () => hrRemForm($("#hrRemForm", box), st, m, () => hrShow(box, alive)));
  $("#hrAddAp", box).addEventListener("click", () => hrApForm($("#hrApForm", box), st, m, () => hrShow(box, alive)));
  $$("[data-rdel]", box).forEach(b => b.addEventListener("click", async () => {
    if (!confirm(ht("Delete this reminder?"))) return;
    try { await api("/api/hrm/reminders/" + b.dataset.rdel, { method: "DELETE" }); toast(ht("Reminder deleted.")); hrShow(box, alive); } catch (e) { toast(e.message, true); }
  }));
  $$("[data-rsend]", box).forEach(b => b.addEventListener("click", () => busy(b, async () => {
    try { await api(`/api/hrm/reminders/${b.dataset.rsend}/send`, { method: "POST" }); toast(ht("Sent. Check the phone.")); hrShow(box, alive); } catch (e) { toast(e.message, true); }
  })));
  $$("[data-ap]", box).forEach(b => b.addEventListener("click", async () => {
    const id = b.dataset.id, act = b.dataset.ap;
    try {
      if (act === "delete") { if (!confirm(ht("Delete this appointment?"))) return; await api("/api/hrm/appointments/" + id, { method: "DELETE" }); toast(ht("Deleted.")); }
      else { if (act === "cancelled" && !confirm(ht("Cancel this appointment and its reminders?"))) return;
        await api("/api/hrm/appointments/" + id, { method: "PATCH", body: { status: act } }); toast(ht(act === "done" ? "Marked as done." : "Appointment cancelled.")); }
      hrShow(box, alive);
    } catch (e) { toast(e.message, true); }
  }));
  $$(".hr-phone", box).forEach(f => f.addEventListener("submit", async e => {
    e.preventDefault();
    try { const r = await api("/api/hrm/care/phone", { method: "PUT", body: { member_id: +f.dataset.pm, phone: f.phone.value } }); toast(ht(r.phone ? "Number saved." : "Number removed.")); hrShow(box, alive); }
    catch (err) { toast(err.message, true); }
  }));
  $$("[data-test]", box).forEach(b => b.addEventListener("click", () => busy(b, async () => {
    try { await api("/api/hrm/care/test", { method: "POST", body: { member_id: +b.dataset.test, channel: st.channels.whatsapp ? "whatsapp" : "sms" } }); toast(ht("Test sent. Check the phone.")); }
    catch (e) { toast(e.message, true); }
  })));
}
function hrRemForm(el, st, who, done) {
  el.innerHTML = `<form class="card soft mb" id="hrRf">
    <fieldset class="hr-seg"><legend>${esc(ht("Type"))}</legend>${[["medicine", "Medicine"], ["test", "Repeat test"], ["custom", "Other"]].map(([v, l], i) => `<label><input type="radio" name="kind" value="${v}"${i ? "" : " checked"}> ${esc(ht(l))}</label>`).join("")}</fieldset>
    <div class="g2"><div><label for="rfM">${esc(ht("For"))}</label><select id="rfM" name="member_id">${HR.members.map(x => `<option value="${x.id}"${x.id === who.id ? " selected" : ""}>${esc(hrWho(x))}</option>`).join("")}</select></div>
      <div><label for="rfT" id="rfTl">${esc(ht("Medicine (as your doctor prescribed)"))}</label><input id="rfT" name="title" required maxlength="120" placeholder="${esc(ht("e.g. thyroid tablet"))}"></div>
      <div><label for="rfD">${esc(ht("Date"))}</label><input id="rfD" type="date" name="date" min="${hrToday()}" value="${hrToday()}" required></div>
      <div><label>${esc(ht("Time"))}</label><div class="hr-times"><input type="time" class="rfTm" value="08:00" required aria-label="${esc(ht("Time"))}"></div><button type="button" class="btn o sm mt" id="rfMore">+ ${esc(ht("Add another time"))}</button></div>
      <div><label for="rfR">${esc(ht("Repeat"))}</label><select id="rfR" name="repeat">${Object.entries(HR_REP).map(([k, v]) => `<option value="${k}"${k === "daily" ? " selected" : ""}>${esc(ht(v))}</option>`).join("")}</select></div>
      <div><label for="rfN">${esc(ht("For how many days"))}</label><select id="rfN" name="days"><option value="0">${esc(ht("Until I delete it"))}</option>${[3, 5, 7, 10, 14, 30, 60, 90].map(n => `<option value="${n}">${esc(ht("{0} days", n))}</option>`).join("")}</select></div>
    </div>
    <label for="rfO">${esc(ht("Note (optional)"))}</label><input id="rfO" name="note" maxlength="200" placeholder="${esc(ht("e.g. after breakfast"))}">
    <div id="rfCh">${hrChannelPicker(st, who.id)}</div>
    <p class="mini"><button class="btn p">${esc(ht("Save reminder"))}</button> <button type="button" class="btn o" id="rfX">${esc(ht("Close"))}</button></p><div class="msg" id="rfE" role="alert"></div></form>`;
  const f = $("#hrRf", el);
  f.scrollIntoView({ block: "center", behavior: "smooth" }); $("#rfT", f).focus();
  $("#rfX", f).addEventListener("click", () => el.innerHTML = "");
  $("#rfMore", f).addEventListener("click", () => { const w = $(".hr-times", f); if (w.children.length < 4) w.insertAdjacentHTML("beforeend", `<input type="time" class="rfTm" value="${["14:00", "20:00", "22:00"][w.children.length - 1] || "20:00"}" aria-label="${esc(ht("Time"))}">`); });
  $("#rfM", f).addEventListener("change", e => $("#rfCh", f).innerHTML = hrChannelPicker(st, +e.target.value));
  $$("[name=kind]", f).forEach(r => r.addEventListener("change", () => { const k = $("[name=kind]:checked", f).value;
    $("#rfTl", f).textContent = ht(k === "medicine" ? "Medicine (as your doctor prescribed)" : k === "test" ? "Which test" : "What to remind about");
    $("#rfT", f).placeholder = ht(k === "medicine" ? "e.g. thyroid tablet" : k === "test" ? "e.g. HbA1c" : "e.g. Collect X-ray report");
    $("#rfR", f).value = k === "medicine" ? "daily" : "none"; if (k === "test") $("#rfD", f).value = hrToday(90); }));
  f.addEventListener("submit", e => { e.preventDefault(); const btn = $("button.p", f);
    busy(btn, async () => {
      const base = { member_id: +$("#rfM", f).value, kind: $("[name=kind]:checked", f).value, title: $("#rfT", f).value.trim(), date: $("#rfD", f).value,
                     repeat: $("#rfR", f).value, days: +$("#rfN", f).value, note: $("#rfO", f).value.trim(), channel: $("[name=channel]:checked", f).value };
      try { let last; for (const tm of [...new Set($$(".rfTm", f).map(x => x.value).filter(Boolean))]) last = await api("/api/hrm/reminders", { method: "POST", body: { ...base, time: tm } });
        if (base.channel === "app") hrAskNotify(); toast(ht("Reminder set for") + " " + hrWhen(last.due_at)); done(); }
      catch (err) { say($("#rfE", f), false, esc(err.message)); }
    }); });
}
function hrApForm(el, st, who, done) {
  el.innerHTML = `<form class="card soft mb" id="hrAf"><div class="g2">
      <div><label for="afM">${esc(ht("For"))}</label><select id="afM">${HR.members.map(x => `<option value="${x.id}"${x.id === who.id ? " selected" : ""}>${esc(hrWho(x))}</option>`).join("")}</select></div>
      <div><label for="afS">${esc(ht("Specialty"))}</label><select id="afS">${(st.specialties || []).map(x => `<option value="${esc(x)}">${esc(ht(x))}</option>`).join("")}</select></div>
      <div><label for="afDr">${esc(ht("Doctor's name"))}</label><input id="afDr" maxlength="80" placeholder="Dr. …"></div>
      <div><label for="afH">${esc(ht("Hospital or clinic"))}</label><input id="afH" maxlength="120"></div>
      <div><label for="afD">${esc(ht("Date"))}</label><input id="afD" type="date" min="${hrToday()}" value="${hrToday(1)}" required></div>
      <div><label for="afT">${esc(ht("Time"))}</label><input id="afT" type="time" value="10:00" required></div>
      <div><label for="afP">${esc(ht("Clinic phone (optional)"))}</label><input id="afP" type="tel" inputmode="tel" maxlength="30"></div>
      <div><label for="afN">${esc(ht("Note (optional)"))}</label><input id="afN" maxlength="200" placeholder="${esc(ht("e.g. Ask about thyroid results"))}"></div></div>
    <fieldset class="hr-seg"><legend>${esc(ht("Remind"))}</legend><label><input type="checkbox" id="afD1" checked> ${esc(ht("1 day before"))}</label><label><input type="checkbox" id="afH2" checked> ${esc(ht("2 hours before"))}</label></fieldset>
    <div id="afCh">${hrChannelPicker(st, who.id)}</div>
    <p class="mini"><button class="btn p">${esc(ht("Save appointment"))}</button> <button type="button" class="btn o" id="afX">${esc(ht("Close"))}</button></p><div class="msg" id="afE" role="alert"></div></form>`;
  const f = $("#hrAf", el);
  f.scrollIntoView({ block: "center", behavior: "smooth" });
  $("#afX", f).addEventListener("click", () => el.innerHTML = "");
  $("#afM", f).addEventListener("change", e => $("#afCh", f).innerHTML = hrChannelPicker(st, +e.target.value));
  f.addEventListener("submit", e => { e.preventDefault(); const btn = $("button.p", f);
    busy(btn, async () => {
      try { const r = await api("/api/hrm/appointments", { method: "POST", body: { member_id: +$("#afM", f).value, specialty: $("#afS", f).value, doctor: $("#afDr", f).value.trim(), hospital: $("#afH", f).value.trim(),
          date: $("#afD", f).value, time: $("#afT", f).value, doctor_phone: $("#afP", f).value.trim(), notes: $("#afN", f).value.trim(),
          remind: { day_before: $("#afD1", f).checked, hours_before: $("#afH2", f).checked, channel: $("[name=channel]:checked", f).value } } });
        if (r.channel === "app") hrAskNotify(); toast(ht("Appointment saved")); done(); }
      catch (err) { say($("#afE", f), false, esc(err.message)); }
    }); });
}
// On-screen reminders: checked every 45 s while a citizen has the portal open (any page).
const hrShown = new Set();
async function hrPoll() {
  if (!ME || ME.role !== "citizen" || document.hidden || hrPoll.busy) return;
  hrPoll.busy = true;
  try {
    const r = await fetch("/api/hrm/reminders/due", { credentials: "same-origin", headers: { "X-SP-Request": "1" } });
    const due = r.ok ? await r.json() : [];
    if (Array.isArray(due) && due.length) {
      await hrLoadText();
      for (const x of due) { const k = x.id + "@" + x.due_at; if (hrShown.has(k)) continue; hrShown.add(k); const text = hrClean(x.text);
        toast("🔔 " + text);
        try { if ("Notification" in window && Notification.permission === "granted") { const reg = "serviceWorker" in navigator && await navigator.serviceWorker.getRegistration();
          const o = { body: text, tag: "hrm-" + x.id, icon: "/icon-192.png", data: { url: "/#hrm" } }; if (reg) reg.showNotification(ht("Health reminder"), o); else new Notification(ht("Health reminder"), o); } } catch (e) {}
        try { navigator.vibrate && navigator.vibrate([200, 100, 200]); } catch (e) {} }
    }
  } catch (e) {}
  hrPoll.busy = false;
}
setInterval(hrPoll, 45000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) hrPoll(); });

// ---- Health camps page: official Tamil Nadu camp programmes (facts and links only; no invented camp dates)
const hrCampPrograms = () => `<details class="card mb hr-progs"><summary><b>🏥 ${esc(ht("Official health camp programmes in Tamil Nadu"))}</b></summary>
  <p class="muted"><small>${esc(ht("Camp dates for each village are not published online. Camps that your Panchayat or health centre announces appear above."))}</small></p>
  <div class="hr-prog-list">
    <div><b>கலைஞரின் வருமுன் காப்போம் · Kalaignar Varumun Kappom</b><p>${esc(ht("Free preventive health camps in rural areas run by the Tamil Nadu Health Department: check-ups and screening for blood pressure, sugar and other common conditions, with referral to hospitals when needed."))}</p></div>
    <div><b>மக்களைத் தேடி மருத்துவம் · Makkalai Thedi Maruthuvam</b><p>${esc(ht("Health workers visit homes to check and give medicines for blood pressure and diabetes, and provide palliative care and physiotherapy for people who cannot travel."))}</p></div>
    <div><b>நலம் காக்கும் ஸ்டாலின் · Nalam Kaakkum Stalin</b><p>${esc(ht("Specialist medical camps across Tamil Nadu with free tests and consultations by specialist doctors."))}</p></div>
  </div>
  <p><small>${esc(ht("Ask at your Primary Health Centre or the Village Health Nurse for the next camp date, or call 104, the free health helpline."))}</small></p>
  <p class="mini"><a class="btn o sm" href="https://tnhealth.tn.gov.in/" target="_blank" rel="noopener">tnhealth.tn.gov.in ↗</a> <a class="btn o sm" href="https://nhm.tn.gov.in/" target="_blank" rel="noopener">nhm.tn.gov.in ↗</a></p></details>`;

// ------------------------------------------------------------------ site assistant (round button, bottom right, every page)
// Answers come from POST /api/chat (backend/chatbot.py). With an AI key on the server it answers any question in the language
// it was asked in, using this site's data for panchayats and schemes; without one, the site's facts are shown as cards.
// Voice: the microphone button records a question (POST /api/chat/voice turns it into text in the language spoken and
// answers in that language); answers are read aloud with the device's voice, or the server's voice (/api/chat/speak).
(function chatAssistant() {
  const SS = { get(k, d) { try { return JSON.parse(sessionStorage.getItem(k)) ?? d; } catch (e) { return d; } },
               set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const IC_CHAT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M8.5 10.5h7M8.5 14h4.5"/></svg>';
  const IC_X = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const IC_MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
  const IC_STOP = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>';
  const IC_SPK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/></svg>';
  const IC_SEND = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12l16-8-6 16-2.5-6.5z"/></svg>';
  const fab = document.createElement("button");
  fab.className = "chatfab"; fab.type = "button"; fab.innerHTML = IC_CHAT;
  fab.setAttribute("aria-haspopup", "dialog"); fab.setAttribute("aria-controls", "chatbox");
  const box = document.createElement("section");
  box.className = "chatbox"; box.id = "chatbox"; box.hidden = true; box.setAttribute("role", "dialog");
  box.innerHTML = `<div class="ch"><div><b data-i="chat_title"></b><small data-i="chat_sub"></small></div>
    <button type="button" class="cnew" data-i="chat_clear"></button><button type="button" class="cx">${IC_X}</button></div>
    <div class="chatlog" aria-live="polite"></div>
    <div class="chatrec" hidden><span class="dot"></span><span class="rt"></span></div>
    <form class="chatin"><textarea rows="1" maxlength="600" data-ip="chat_ph"></textarea><button type="button" class="cmic">${IC_MIC}</button><button type="submit">${IC_SEND}</button></form>
    <div class="chatnote" data-i="chat_note"></div>`;
  document.body.append(fab, box);
  const log = box.querySelector(".chatlog"), form = box.querySelector("form"), ta = box.querySelector("textarea"), sendBtn = form.querySelector("button[type=submit]");
  const micBtn = form.querySelector(".cmic"), recBar = box.querySelector(".chatrec");
  let hist = SS.get("sp_chat", []), busyNow = false, recording = false;

  function labels() {
    box.querySelectorAll("[data-i]").forEach(e => e.textContent = t(e.dataset.i));
    ta.placeholder = t("chat_ph");
    fab.title = t("chat_open"); fab.setAttribute("aria-label", t("chat_open"));
    box.setAttribute("aria-label", t("chat_title"));
    box.querySelector(".cx").setAttribute("aria-label", t("chat_close")); sendBtn.setAttribute("aria-label", t("chat_send"));
    micBtn.setAttribute("aria-label", t(recording ? "chat_mic_stop" : "chat_mic")); micBtn.title = t(recording ? "chat_mic_stop" : "chat_mic");
  }
  // Follow language changes made anywhere on the page.
  new MutationObserver(() => { labels(); if (!box.hidden && !hist.length) draw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

  const gpBtn = (id, name) => `<button type="button" class="lnk" data-gp="${+id}">${esc(name)}</button>`;
  const row = (k, v) => v === undefined || v === null || v === "" ? "" : `<dt>${esc(t(k))}</dt><dd>${v}</dd>`;
  const rank = r => r ? `${num(r.rank, 0)} / ${num(r.of, 0)}` : null;
  const topList = (list, withBlock) => list && list.length ? `<ol>${list.map(x => `<li>${gpBtn(x.id, x.name)}${withBlock ? ` <span class="sub">(${esc(x.block)})</span>` : ""} – ${num(x.pai2)}</li>`).join("")}</ol>` : "";
  const na = () => `<span class="sub">${esc(t("chat_na"))}</span>`;
  // Every fact a card can show. With a "focus" from the server only the asked-for facts are shown (missing ones say
  // "not on this website yet"); without one, every fact that has a value.
  const GP_F = {
    pai: c => `<div class="sc"><span class="big" style="color:${scoreCol(c.pai2)}">${c.pai2 == null ? "–" : num(c.pai2)}</span>${c.grade ? pill(gradeCls(c.grade), gradeLbl({ grade: c.grade })) : `<span class="sub">${esc(t("no_score"))}</span>`}<span class="sub">${esc(t("pai_overall"))} · ${esc(typeof paiL === "function" ? paiL() : "2023-24")}</span></div>`,
    rank: c => c.rank && c.rank.block ? `<dl>${row("rank_in_block", rank(c.rank.block))}${row("rank_in_district", rank(c.rank.district))}${row("rank_in_state", rank(c.rank.state))}</dl>` : null,
    head: c => { const i = c.info || {}; return i.head_name ? `<dl>${row("head", esc((i.head_title ? i.head_title + ": " : "") + i.head_name + (i.head_phone ? " · " + i.head_phone : "")))}</dl>` : null; },
    secretary: c => { const i = c.info || {}; return i.secretary_name ? `<dl>${row("secretary", esc(i.secretary_name + (i.secretary_phone ? " · " + i.secretary_phone : "")))}</dl>` : null; },
    office: c => { const i = c.info || {}; return i.office_address ? `<dl>${row("office", esc(i.office_address))}${row("office_hours", i.office_hours ? esc(i.office_hours) : null)}</dl>` : null; },
    email: c => c.info && c.info.email ? `<dl>${row("email", esc(c.info.email))}</dl>` : "",
    population: c => c.info && c.info.population ? `<dl>${row("population", num(c.info.population, 0))}</dl>` : null,
    households: c => c.info && c.info.households ? `<dl>${row("households", num(c.info.households, 0))}</dl>` : "",
    wards: c => c.info && c.info.wards ? `<dl>${row("wards", num(c.info.wards, 0))}</dl>` : null,
    officials: c => c.officials && c.officials.length ? `<dl>${row("officials_here", c.officials.map(o => esc(o.name + (o.designation ? " (" + o.designation + ")" : ""))).join(", "))}</dl>` : `<dl>${row("officials_here", esc(t("chat_no_officials")))}</dl>`,
    meetings: c => `<dl>${row("chat_meetings", num((c.meetings || {}).recorded || 0, 0))}</dl>`,
    upcoming: c => { const u = (c.meetings || {}).upcoming || []; return u.length ? `<dl>${row("upcoming", u.map(x => esc(x.title + " – " + x.when + (x.venue ? ", " + x.venue : ""))).join("<br>"))}</dl>` : `<dl>${row("upcoming", esc(t("no_upcoming")))}</dl>`; },
    last: c => { const l = (c.meetings || {}).last; return l ? `<dl>${row("chat_last", esc(l.title + " – " + l.when) + " · " + num(l.attendance_checkins, 0) + " " + esc(t("chat_checkins")))}</dl>` : ""; },
    grievances: c => c.grievances && c.grievances.total ? `<dl>${row("chat_grievances", num(c.grievances.resolved, 0) + " / " + num(c.grievances.total, 0))}</dl>` : null,
    works: c => c.works && c.works.total ? `<dl>${row("chat_works", num(c.works.total, 0))}</dl>` : null,
  };
  const AREA_F = {
    districts_count: c => c.districts_count ? `<dl>${row("chat_districts", num(c.districts_count, 0))}</dl>` : null,
    blocks_count: c => c.blocks_count ? `<dl>${row("chat_blocks", num(c.blocks_count, 0))}</dl>` : null,
    gps: c => `<dl>${row("chat_gps", num(c.village_panchayats, 0))}</dl>`,
    scored: c => `<dl>${row("villages_scored", num(c.scored_pai2, 0))}</dl>`,
    average: c => c.avg_pai2 == null ? null : `<dl>${row("average", num(c.avg_pai2) + " (" + (typeof paiL === "function" ? paiL() : "PAI 2.0") + ")")}</dl>`,
    meetings: c => { const g = c.gram_sabha_minutes; return `<dl>${g ? row("chat_minutes", num(g.with_minutes, 0) + " / " + num(g.gps, 0) + ` <span class="sub">(SabhaSaar, ${esc(g.as_on || "")})</span>`) : ""}${row("chat_meetings", num(c.meetings_recorded_here || 0, 0))}</dl>`; },
    officials: c => `<dl>${row("chat_officials_n", num(c.officials_registered_here || 0, 0))}</dl>`,
    top: c => c.top && c.top.length ? `<div class="sub" style="margin-top:6px">${esc(t("top_villages"))}</div>${topList(c.top, true)}` : null,
    bottom: c => c.bottom && c.bottom.length ? `<div class="sub" style="margin-top:6px">${esc(t("chat_bottom"))}</div>${topList(c.bottom, true)}` : null,
    list: c => c.village_panchayat_names ? `<div class="sub" style="margin-top:6px">${esc(t("chat_gps"))} (${c.village_panchayat_names.length})</div><div style="font-size:.85rem">${c.village_panchayat_names.map(esc).join(", ")}</div>`
      : (c.blocks || c.districts) ? `<ol>${(c.blocks || c.districts).map(x => `<li>${esc(x.name)} <span class="sub">(${num(x.village_panchayats, 0)} ${esc(t("chat_gps"))})</span></li>`).join("")}</ol>` : null,
  };
  function fields(c, table, all) {
    const f = c.focus && c.focus.length ? c.focus : all;
    const focused = c.focus && c.focus.length;
    return f.map(k => { const v = table[k] ? table[k](c) : ""; return v == null ? (focused ? `<dl><dt>${esc(t(k === "pai" ? "pai_overall" : k === "rank" ? "ranking" : k === "gps" ? "chat_gps" : k))}</dt><dd>${na()}</dd></dl>` : "") : v; }).join("");
  }
  function card(c) {
    if (c.type === "gp") {
      return `<div class="ccard"><h4>${esc(c.name)}</h4><div class="sub">${esc(t("block"))}: ${esc(c.block)} · ${esc(t("district"))}: ${esc(c.district)}</div>
        ${fields(c, GP_F, ["pai", "rank", "head", "secretary", "office", "population", "wards", "officials", "meetings", "upcoming", "grievances", "works"])}
        <button type="button" class="btn o go" data-gp="${+c.id}">${esc(t("see_pai"))}</button></div>`;
    }
    if (c.type === "block" || c.type === "district" || c.type === "state") {
      const sub = c.type === "block" ? `${esc(t("block"))} · ${esc(t("district"))}: ${esc(c.district)}` : c.type === "district" ? esc(t("district")) : "";
      return `<div class="ccard"><h4>${esc(c.name)}</h4>${sub ? `<div class="sub">${sub}</div>` : ""}
        ${fields(c, AREA_F, ["districts_count", "blocks_count", "gps", "scored", "average", "meetings", "top", "bottom"])}</div>`;
    }
    if (c.type === "official") {
      return `<div class="ccard"><h4>${esc(c.name)}</h4><dl>${c.items.map(x => `<dt>${esc(x.label)}</dt><dd>${esc(x.value)}</dd>`).join("")}</dl>
        <div class="sub" style="margin-top:6px;font-size:.72rem">${[...new Set(c.items.map(x => x.source + (x.as_on ? " (" + x.as_on + ")" : "")))].map(esc).join(" · ")}</div></div>`;
    }
    if (c.type === "scheme") {
      return `<div class="ccard"><h4>${esc(c.name)}</h4>${c.benefit ? `<div class="sben">✅ ${esc(c.benefit)}</div>` : ""}
        <div class="cchips"><button type="button" data-scheme="${+c.id}">${esc(t("sch_open"))}</button>${c.apply_url && c.status !== "automatic" ? `<a class="capply" href="${esc(c.apply_url)}" target="_blank" rel="noopener">${esc(t("sch_apply_short"))} ↗</a>` : ""}</div></div>`;
    }
    if (c.type === "choices") {
      return `<div class="ccard"><div class="sub">${esc(t("chat_pick"))}</div><ol>${c.items.map(x => `<li><button type="button" class="lnk" data-ask="${esc(x.name + " " + x.block + " block " + x.district)}">${esc(x.name)}</button> <span class="sub">(${esc(x.block)}, ${esc(x.district)})</span></li>`).join("")}</ol></div>`;
    }
    return "";
  }
  // What the read-aloud button reads: the answer, or the help text / place names a card reply shows.
  function sayText(m) {
    if (!m || m.err || m.role === "user") return "";
    if (m.answer) return m.answer.replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#+\s*/gm, "");
    if (m.pages && m.pages.length && I18N.en["faq_" + m.pages[0].page] && !(m.cards || []).length) return t("faq_" + m.pages[0].page);
    const names = (m.cards || []).map(c => c.type === "choices" ? (c.items || []).map(x => x.name).join(", ") : c.name).filter(Boolean);
    return names.length ? (t("chat_found") + " " + names.join(", ")) : "";
  }
  function botHtml(m) {
    if (m.err) return esc(m.err);
    let h = "";
    if (m.answer) h += `<div style="white-space:pre-line">${esc(m.answer.replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#+\s*/gm, ""))}</div>`;
    else if (m.cards && m.cards.some(c => c.type !== "choices" && !(c.focus && c.focus.length))) h += `<div>${esc(t("chat_found"))}</div>`;
    else if (m.cards && m.cards.length) h += "";  // a focused answer or "which one?" choices speak for themselves
    else if (m.pages && m.pages.length && I18N.en["faq_" + m.pages[0].page]) h += `<div style="white-space:pre-line">${esc(t("faq_" + m.pages[0].page))}</div>`;
    else if (m.pages && m.pages.length) h += `<div>${esc(t("chat_pages"))}</div>`;
    else h += `<div>${esc(t("chat_nothing"))}</div>`;
    if (!m.answer || m.cards.some(c => c.type === "choices")) h += (m.cards || []).map(card).join("");
    else h += (m.cards || []).filter(c => c.type === "gp").map(c => `<button type="button" class="btn o go" data-gp="${+c.id}">${esc(c.name)}: ${esc(t("see_pai"))}</button>`).join(" ")
      + ((m.cards || []).some(c => c.type === "scheme") ? `<div class="cchips">${m.cards.filter(c => c.type === "scheme").map(c => `<button type="button" data-scheme="${+c.id}">📋 ${esc(c.name.split(" (")[0])}</button>`).join("")}</div>` : "");
    const i = hist.indexOf(m), lname = (I18N[LANG] && I18N[LANG]._name) || "English", on = speakingIdx === i;
    if (m.tr && m.tr[LANG] && m.tr[LANG] !== sayText(m)) h += `<div class="ctr" lang="${esc(LANG)}"><span class="sub">${esc(lname)}</span><div style="white-space:pre-line">${esc(m.tr[LANG])}</div></div>`;
    if (sayText(m)) h += `<div class="cact"><button type="button" class="cspk${on ? " on" : ""}" data-say="${i}" aria-pressed="${on}" aria-label="${esc(t("chat_listen") + " – " + lname)}" title="${esc(t("chat_listen") + " – " + lname)}">${on ? IC_STOP : IC_SPK}<span>${esc(t("chat_listen"))} · ${esc(lname)}</span></button></div>`;
    if (m.pages && m.pages.length) h += `<div class="cchips">${m.pages.map(p => `<button type="button" data-page="${esc(p.page)}">${esc(t(p.label))}</button>`).join("")}</div>`;
    if (!m.answer && (m.cards || []).some(c => c.type !== "choices" && c.type !== "official")) h += `<div class="sub" style="margin-top:6px;font-size:.72rem">${esc(t("chat_src"))}</div>`;
    return h;
  }
  function draw() {
    const out = [`<div class="cmsg b">${esc(t("chat_hello"))}</div>`];
    if (!hist.length) out.push(`<div class="cchips">${["chat_ex1", "chat_ex2", "chat_ex3"].map(k => `<button type="button" data-ask="${esc(t(k))}">${esc(t(k))}</button>`).join("")}</div>`);
    for (const m of hist) out.push(m.role === "user" ? `<div class="cmsg u">${m.voice ? "🎤 " : ""}${esc(m.text)}</div>` : `<div class="cmsg b${m.answer ? "" : " wide"}">${botHtml(m)}</div>`);
    if (busyNow) out.push(`<div class="cmsg b"><span class="typing" aria-label="${esc(t("chat_typing"))}"><i></i><i></i><i></i></span></div>`);
    log.innerHTML = out.join("");
    log.scrollTop = log.scrollHeight;
  }
  async function ask(text, opt = {}) {
    text = String(text || "").trim().slice(0, 600);
    if (!text || busyNow) return;
    const history = hist.slice(-8).map(m => ({ role: m.role === "user" ? "user" : "bot", text: (m.role === "user" ? m.text : (m.answer || (m.cards || []).map(c => c.name).filter(Boolean).join(", ") || "-")).slice(0, 1500) }));
    hist.push({ role: "user", text, voice: !!opt.voice }); busyNow = true; sendBtn.disabled = true; draw();
    try {
      const ctx = (typeof VIEWGP !== "undefined" && VIEWGP && VIEWGP.id) || (typeof ME !== "undefined" && ME && ME.gp && ME.gp.id) || null;
      const d = await api("/api/chat", { method: "POST", body: { message: text, lang: LANG, history, context_gp: ctx }, timeout: 32000 });
      hist.push({ role: "bot", answer: d.answer, cards: d.cards || [], pages: d.pages || [] });
    } catch (e) {
      hist.push({ role: "bot", err: e.status === 429 || e.status === 408 ? e.message : t("chat_err") });
    }
    busyNow = false; sendBtn.disabled = false;
    hist = hist.slice(-30); SS.set("sp_chat", hist); draw();
    const last = hist[hist.length - 1]; if (opt.voice && last && last.answer) sayAloud(last.answer, LANG, hist.length - 1);
  }
  // ---------------------------------------------------------------- voice
  const BCP = { en: "en-IN", ta: "ta-IN", hi: "hi-IN", te: "te-IN", kn: "kn-IN", ml: "ml-IN", bn: "bn-IN", mr: "mr-IN", gu: "gu-IN", pa: "pa-IN", or: "or-IN", ur: "ur-IN" };
  const SCRIPTS = [[/[஀-௿]/, "ta"], [/[ఀ-౿]/, "te"], [/[ಀ-೿]/, "kn"], [/[ഀ-ൿ]/, "ml"], [/[ঀ-৿]/, "bn"],
    [/[઀-૿]/, "gu"], [/[਀-੿]/, "pa"], [/[଀-୿]/, "or"], [/[؀-ۿ]/, "ur"], [/[ऀ-ॿ]/, "hi"]];
  const langOf = (text, hint) => { for (const [re, c] of SCRIPTS) if (re.test(text)) return c === "hi" && (hint === "mr" || LANG === "mr") ? "mr" : c; return /[a-z]/i.test(text) ? "en" : (hint || LANG); };
  let audioEl = null, speakingIdx = -1;
  function stopSpeaking() { try { speechSynthesis.cancel(); } catch (e) {} if (audioEl) { audioEl.pause(); audioEl = null; } const was = speakingIdx; speakingIdx = -1; if (was >= 0 && !box.hidden) draw(); }
  function deviceVoice(code) {
    try { const vs = speechSynthesis.getVoices(); const want = BCP[code] || code;
      return vs.find(v => v.lang === want) || vs.find(v => v.lang.replace("_", "-").toLowerCase().startsWith(code + "-")) || vs.find(v => v.lang.toLowerCase() === code) || null; } catch (e) { return null; }
  }
  // Read a reply aloud in the language chosen on the site (any of the 12). A reply written in another language is first put
  // into the chosen language (shown under the reply). The device's own voice is used when it has one for the language (instant,
  // works offline); otherwise the server's voice. Long text is read sentence by sentence, because some browsers stop after ~15 s.
  function speakDevice(v, text, done) {
    const parts = text.match(/[^.!?।॥\n]+[.!?।॥]*\s*/g) || [text], chunks = [];
    for (const p of parts) { const last = chunks[chunks.length - 1]; if (last && (last + p).length < 180) chunks[chunks.length - 1] = last + p; else chunks.push(p); }
    chunks.forEach((c, n) => { const u = new SpeechSynthesisUtterance(c.trim()); u.voice = v; u.lang = v.lang; u.rate = 0.95;
      if (n === chunks.length - 1) { u.onend = done; u.onerror = done; } speechSynthesis.speak(u); });
  }
  async function sayAloud(text, hint, idx, opt = {}) {
    stopSpeaking(); if (!text) return; speakingIdx = idx; draw();
    const done = () => { if (speakingIdx === idx) { speakingIdx = -1; draw(); } };
    const m = hist[idx];
    let code = opt.lang || LANG;
    if (!opt.lang && langOf(text, hint) !== code) {  // reply is in another language: translate it into the chosen one
      m.tr = m.tr || {};
      if (!m.tr[code]) {
        if (!navigator.onLine) { code = langOf(text, hint); }
        else {
          try { m.tr[code] = (await api("/api/chat/translate", { method: "POST", body: { text: text.slice(0, 1500), to: code }, timeout: 15000 })).text; SS.set("sp_chat", hist); }
          catch (e) { code = langOf(text, hint); }
        }
      }
      if (m.tr[code]) text = m.tr[code];
      if (speakingIdx !== idx) return; draw();
    }
    const clean = text.replace(/https?:\/\/\S+/g, "").replace(/[*#_`>|]/g, " ").slice(0, 1500);
    const v = deviceVoice(code);
    if (v && "speechSynthesis" in window) { speakDevice(v, clean, done); return; }
    try {  // no voice on this device for the language: ask the server to read it
      const r = await fetch("/api/chat/speak", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-SP-Request": "1" }, body: JSON.stringify({ text: clean, lang: code }) });
      if (!r.ok) throw new Error(String(r.status));
      if (speakingIdx !== idx) return;
      const url = URL.createObjectURL(await r.blob()); audioEl = new Audio(url);
      audioEl.onended = audioEl.onerror = () => { URL.revokeObjectURL(url); done(); }; await audioEl.play();
    } catch (e) {
      const en = deviceVoice("en");
      if (en && code === "en") speakDevice(en, clean, done);
      else { done(); toast(navigator.onLine ? t("chat_no_voice") : t("err_offline"), true); }
    }
  }
  try { speechSynthesis.getVoices(); speechSynthesis.onvoiceschanged = () => {}; } catch (e) {}
  let rec = null, chunks = [], recTimer = null, recStart = 0, serverVoice = SS.get("sp_voice_srv", true), sr = null;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  function setRec(on) {
    recording = on; micBtn.classList.toggle("on", on); micBtn.innerHTML = on ? IC_STOP : IC_MIC; recBar.hidden = !on; labels();
    clearInterval(recTimer);
    if (on) { recStart = Date.now(); const tick = () => { const s2 = Math.floor((Date.now() - recStart) / 1000); recBar.querySelector(".rt").textContent = t("chat_listening") + " 0:" + String(s2).padStart(2, "0"); if (s2 >= 45) stopRec(); }; tick(); recTimer = setInterval(tick, 500); }
  }
  function stopRec() { if (rec && rec.state !== "inactive") rec.stop(); if (sr) { try { sr.stop(); } catch (e) {} } }
  function browserListen() {  // no AI key on the server: the browser's own speech recognition, in the site language
    if (!SR) { toast(t("chat_voice_off"), true); return; }
    sr = new SR(); sr.lang = BCP[LANG] || "en-IN"; sr.interimResults = false; sr.maxAlternatives = 1;
    sr.onresult = e => { const txt = e.results[0][0].transcript; if (txt) ask(txt, { voice: true }); };
    sr.onerror = e => { if (e.error !== "aborted" && e.error !== "no-speech") toast(t("chat_mic_err"), true); };
    sr.onend = () => { sr = null; setRec(false); };
    try { sr.start(); setRec(true); } catch (e) { sr = null; toast(t("chat_mic_err"), true); }
  }
  async function startRec() {
    stopSpeaking();
    if (!serverVoice) return browserListen();
    if (!navigator.mediaDevices || !window.MediaRecorder) return browserListen();
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
    catch (e) { toast(t("chat_mic_denied"), true); return; }
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].find(x => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(x)) || "";
    try { rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined); } catch (e) { stream.getTracks().forEach(x => x.stop()); return browserListen(); }
    chunks = [];
    rec.ondataavailable = e => { if (e.data && e.data.size) chunks.push(e.data); };
    rec.onstop = () => { stream.getTracks().forEach(x => x.stop()); setRec(false); const blob = new Blob(chunks, { type: (rec.mimeType || type || "audio/webm").split(";")[0] }); rec = null;
      if (Date.now() - recStart < 700 || blob.size < 1200) { toast(t("chat_too_short"), true); return; } sendVoice(blob); };
    rec.start(); setRec(true);
  }
  async function sendVoice(blob) {
    if (busyNow) return;
    const history = hist.slice(-8).map(m => ({ role: m.role === "user" ? "user" : "bot", text: (m.role === "user" ? m.text : (m.answer || "-")).slice(0, 1500) }));
    const mine = { role: "user", text: t("chat_heard"), voice: true }; hist.push(mine); busyNow = true; sendBtn.disabled = micBtn.disabled = true; draw();
    const fd = new FormData(); fd.append("audio", blob, "question." + (blob.type.includes("mp4") ? "mp4" : blob.type.includes("ogg") ? "ogg" : "webm"));
    fd.append("lang", LANG); fd.append("history", JSON.stringify(history));
    const ctx = (typeof VIEWGP !== "undefined" && VIEWGP && VIEWGP.id) || (typeof ME !== "undefined" && ME && ME.gp && ME.gp.id) || null; if (ctx) fd.append("context_gp", ctx);
    let d = null;
    try { d = await api("/api/chat/voice", { method: "POST", form: fd, timeout: 55000 }); mine.text = d.transcript;
      hist.push({ role: "bot", answer: d.answer, cards: d.cards || [], pages: d.pages || [], lang: d.lang }); }
    catch (e) {
      hist.pop();
      if (e.status === 503) { serverVoice = false; SS.set("sp_voice_srv", false); hist.push({ role: "bot", err: t("chat_voice_browser") }); }
      else hist.push({ role: "bot", err: e.message || t("chat_err") });
    }
    busyNow = false; sendBtn.disabled = micBtn.disabled = false; hist = hist.slice(-30); SS.set("sp_chat", hist); draw();
    if (d && d.answer) sayAloud(d.answer, d.lang, hist.length - 1, { lang: langOf(d.answer, d.lang) });  // spoken question: answer in the language spoken
  }
  micBtn.addEventListener("click", () => { if (recording) stopRec(); else startRec(); });

  function openBox(on) {
    box.hidden = !on; fab.setAttribute("aria-expanded", String(on)); fab.innerHTML = on ? IC_X : IC_CHAT;
    if (!on) { stopSpeaking(); if (recording) stopRec(); }
    if (on) { labels(); draw(); setTimeout(() => ta.focus(), 30); }
  }
  fab.addEventListener("click", () => openBox(box.hidden));
  // Wake the server (and its database connection) as soon as the visitor reaches for the chat, so the first answer is quicker.
  let warmed = 0; const warm = () => { if (Date.now() - warmed < 120000 || !navigator.onLine) return; warmed = Date.now(); fetch("/api/ping", { credentials: "same-origin" }).catch(() => {}); };
  fab.addEventListener("pointerenter", warm); fab.addEventListener("focus", warm); fab.addEventListener("touchstart", warm, { passive: true });
  box.querySelector(".cx").addEventListener("click", () => { openBox(false); fab.focus(); });
  box.querySelector(".cnew").addEventListener("click", () => { hist = []; SS.set("sp_chat", hist); draw(); ta.focus(); });
  box.addEventListener("keydown", e => { if (e.key === "Escape") { openBox(false); fab.focus(); } });
  form.addEventListener("submit", e => { e.preventDefault(); const v = ta.value; ta.value = ""; ta.style.height = ""; ask(v); });
  ta.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  ta.addEventListener("input", () => { ta.style.height = ""; ta.style.height = Math.min(ta.scrollHeight, 120) + "px"; });
  log.addEventListener("click", async e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.ask) return ask(b.dataset.ask);
    if (b.dataset.say) { const i = +b.dataset.say, m = hist[i]; if (speakingIdx === i) { stopSpeaking(); return; } if (m) sayAloud(sayText(m), m.lang, i); return; }
    if (b.dataset.scheme) { location.hash = "schemes?id=" + b.dataset.scheme; if (matchMedia("(max-width:640px)").matches) openBox(false); return; }
    if (b.dataset.page) { go(b.dataset.page); if (matchMedia("(max-width:640px)").matches) openBox(false); return; }
    if (b.dataset.gp) {
      try { const d = await api("/api/pai/gp/" + b.dataset.gp); VIEWGP = d.gp; store.set("sp_last_gp", d.gp); go("panchayat"); if (matchMedia("(max-width:640px)").matches) openBox(false); }
      catch (err) { toast(err.message, true); }
    }
  });
  labels();
})();

}

