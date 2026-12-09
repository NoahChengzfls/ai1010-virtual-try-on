"""Export a private, self-contained blind review page; never publish it to GitHub."""
import argparse
import base64
import html
import mimetypes
import re
from pathlib import Path


def export(run: Path, destination: Path):
    source = run / 'blind' / 'rating.html'
    text = source.read_text(encoding='utf-8')
    def embed(match):
        image = (source.parent / html.unescape(match.group(1))).resolve()
        mime = mimetypes.guess_type(image)[0]
        if mime not in ('image/png', 'image/jpeg', 'image/webp'):
            raise ValueError('Unexpected media type in review')
        return 'src="data:' + mime + ';base64,' + base64.b64encode(image.read_bytes()).decode() + '"'
    text = re.sub(r'src="([^"]+)"', embed, text)
    intro = '''<aside style="background:#fff4dd;padding:16px">
<b>AI 1010 · 私人试穿盲评</b>
<p>每组从左到右为：人物原照、目标服装、生成结果。提示词名称已隐藏。
请按下方评分标准，对颜色、图案与轮廓、人物与场景保持、瑕疵分别打 1–5 分（5 最好），
再判断能否用作购物预览。请选择自己的真实判断；没有预填分数。</p>
<p>填写 Rater ID（例如 R1），完成全部结果后点击 Export CSV，把导出的 CSV 发回即可分析。
页面不向服务器上传评分。仅一位参与者、一个正面姿势；结果不能验证尺码或真实合身程度。
未返回图片的请求单独记入运行统计，不出现在评分页。</p></aside>'''
    text = text.replace('<header>', intro + '<header>', 1)
    rubric = Path('docs/rubric.md').read_text(encoding='utf-8')
    text = text.replace('<script>', '<details><summary>完整评分标准 / Frozen rubric v1</summary>'
                        '<pre style="white-space:pre-wrap">' + html.escape(rubric) + '</pre></details><script>', 1)
    # Require the usability judgment as well as the four numeric scores.
    text = text.replace("const d=collect();let csv=", "const d=collect();if(Object.values(d).some(row=>C.slice(0,-1).some(c=>!row[c]))){alert('Please finish every score and usability choice.');return;}let csv=")
    text = re.sub(r'filter\(r=>\[[^\]]+\]\.every\(c=>r\[c\]\)\)',
                  'filter(r=>C.slice(0,-1).every(c=>r[c]))', text)
    if 'baseline' in text or 'improved_prompt' in text or re.search(r'<img[^>]+src="(?!data:)', text):
        raise ValueError('Review contains unblinded labels or external image paths')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding='utf-8')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    print(export(args.run, args.destination))
