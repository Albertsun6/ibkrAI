"""设置页必须能渲染邮件验证码模板，并将发件凭证留在运营端。"""

from html.parser import HTMLParser

from ibkr_engine.web.app import TEMPLATES


class Controls(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.by_id = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.by_id[attrs["id"]] = (tag, attrs)


def test_settings_renders_supabase_token_as_template_text_with_no_smtp_credentials_form():
    html = TEMPLATES.get_template("desktop_settings.html").render(desktop_view="isolated")
    page = Controls(html)
    assert "{{ .Token }}" in html
    assert "smtp.gmail.com" in html and "587" in html and "465" in html
    assert page.by_id["email"][1]["type"] == "email"
    assert "value" not in page.by_id["ai-key"][1]
    assert not any("smtp" in field for field, (tag, _) in page.by_id.items() if tag == "input")
    # 未从本机读取项目配置前，外链不能指向默认或任意其他租户。
    assert "hidden" in page.by_id["admin-links"][1]
    for key in ("smtp-link", "templates-link"):
        assert "href" not in page.by_id[key][1]
        assert "noreferrer" in page.by_id[key][1]["rel"]


def test_ai_credentials_and_actual_email_delivery_are_labelled_separately():
    html = TEMPLATES.get_template("desktop_settings.html").render(desktop_view="isolated")
    assert "Gemini 4 Hydrogen" in html and "API 配额" in html
    assert "codex login status" in html and "OpenAI API" in html
    assert "实际送达情况以收件箱" in html
    assert "服务器已接受验证码请求" in html
