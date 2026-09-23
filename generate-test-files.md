# Test File Generation Notes

Commands needed to regenerate generated test fixtures.

## Python Fixtures

```powershell
python generate-test-files.py
```

The script uses the optional `images`, `jsonlz4`, and `fonts` dependencies.

This covers:

- `test-files/sqlite/good.sqlite`
- `test-files/wave/good.wav`
- `test-files/wave/bad.truncated-data.wav`
- `test-files/images/good.animated.gif`
- `test-files/images/bad.truncated-later-frame.gif`
- `test-files/pdf/bad.stream.badtest.pdf`
- `test-files/jsonlz4/good.jsonlz4`
- `test-files/jsonlz4/bad.magic.jsonlz4`
- `test-files/jsonlz4/bad.json.jsonlz4`
- `test-files/jsonlz4/bad.truncated.jsonlz4`
- `test-files/vobsub/good.idx`
- `test-files/vobsub/bad.timestamp.idx`
- `test-files/vobsub/good.sub`
- `test-files/vobsub/bad.not-vobsub.sub`
- `test-files/vobsub/bad.truncated.sub`
- `test-files/mobi/good.mobi`
- `test-files/mobi/bad.not-mobi.mobi`
- `test-files/mobi/bad.truncated.mobi`
- `test-files/mobi/bad.zero-length-record.mobi`
- `test-files/mobi/good.zero-length-aux-record.mobi`
- `test-files/fonts/good.ttf`
- `test-files/fonts/good.woff`
- `test-files/fonts/good.woff2`
- `test-files/fonts/good.ttc`
- `test-files/fonts/bad.not-font.ttf`
- `test-files/fonts/bad.truncated.ttf`
- `test-files/fonts/bad.corrupt.woff2`
- `test-files/office/good.docx`
- `test-files/office/good.docm`
- `test-files/office/good.xlsx`
- `test-files/office/good.xlsm`
- `test-files/office/good.pptx`
- `test-files/office/good.pptm`
- `test-files/office/bad.missing-main.docx`
- `test-files/office/bad.malformed-member.docx`
- `test-files/office/bad.wrong-content-type.docm`
- `test-files/office/bad.recovered.docx`
- `test-files/m3u8/bad.invalid-utf8.m3u8`
- `test-files/nfo/bad.control-chars.nfo`

## Video Fixture

```powershell
ffmpeg -y -f lavfi -i testsrc=size=16x16:rate=1 -frames:v 1 -pix_fmt yuv420p test-files\videos\good.mp4
```
