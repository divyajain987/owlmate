import pytest

from owlmate_local.config import Settings, SmtpSettings, read_env_file
from owlmate_local.mailer import MailError, SmtpMailer

from .smtp_sink import SmtpSink


@pytest.fixture
def sink():
    s = SmtpSink()
    yield s
    s.shutdown()
    s.server_close()


def local(port, **kw):
    return SmtpSettings(host="127.0.0.1", port=port, sender="owlmate@example.com", security="none", **kw)


def test_sends_a_real_smtp_message(sink):
    SmtpMailer(local(sink.port)).send("aarav@example.com", "Your OwlMate verification code", "Code: 123456\n")
    [msg] = sink.messages
    assert msg["To"] == "aarav@example.com" and msg["From"] == "owlmate@example.com"
    assert msg["Subject"] == "Your OwlMate verification code" and "123456" in msg.get_payload()


def test_unencrypted_login_is_only_allowed_to_this_mac():
    assert SmtpMailer(local(1025)).configured
    remote = SmtpSettings(host="smtp.example.com", sender="a@b.co", security="none")
    assert not SmtpMailer(remote).configured
    with pytest.raises(MailError, match="isn't set up"):
        SmtpMailer(remote).send("x@y.co", "s", "b")
    assert not SmtpMailer(SmtpSettings()).configured
    assert not SmtpMailer(SmtpSettings(host="h", sender="a@b.co", security="weird")).configured


def test_failure_message_has_no_password_or_server_text():
    mailer = SmtpMailer(local(1, password="hunter2-secret"))  # nothing listens on port 1
    with pytest.raises(MailError) as e:
        mailer.send("x@y.co", "s", "b")
    assert "hunter2-secret" not in str(e.value) and "config.env" in str(e.value)
    assert "hunter2-secret" not in repr(mailer.settings)


def test_settings_come_from_config_file_and_environment(tmp_path, monkeypatch):
    cfg = tmp_path / "config.env"
    cfg.write_text(
        "# mail\nOWLMATE_SMTP_HOST=smtp.gmail.com\nOWLMATE_SMTP_PORT=465\n"
        'OWLMATE_SMTP_USER="me@gmail.com"\nOWLMATE_SMTP_PASSWORD=abcd efgh\nOWLMATE_SMTP_SECURITY=ssl\n'
    )
    assert read_env_file(tmp_path / "missing.env") == {}
    monkeypatch.setenv("OWLMATE_CONFIG", str(cfg))
    monkeypatch.setenv("OWLMATE_SMTP_PORT", "587")  # the environment wins over the file
    monkeypatch.setenv("OWLMATE_SMTP_SECURITY", "starttls")
    smtp = Settings.from_env().smtp
    assert (smtp.host, smtp.port, smtp.username, smtp.sender, smtp.security) == (
        "smtp.gmail.com", 587, "me@gmail.com", "me@gmail.com", "starttls")
    assert smtp.password == "abcd efgh" and smtp.configured
