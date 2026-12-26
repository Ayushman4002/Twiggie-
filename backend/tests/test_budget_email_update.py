import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
os.environ.setdefault("SUPABASE_URL","https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY","test-key")
os.environ.setdefault("SUPABASE_PUBLIC_KEY","test-key")
os.environ.setdefault("GROQ_API_KEY","test-key")

class BudgetTests(unittest.TestCase):
    def test_optional_budget(self):
        from app.services.catalogue_service import effective_budget
        self.assertIsNone(effective_budget({"budget":None},None))
        self.assertEqual(effective_budget({"budget":None},100),100)
        self.assertEqual(effective_budget({"budget":500},900),500)
    def test_chat_turn(self):
        from app.agent.graph import start_turn, AgentContext
        from langchain_core.messages import HumanMessage

        runtime = SimpleNamespace(
            context=AgentContext(
                None, None, "user", {"budget": None}
            )
        )

        result = start_turn({
            "messages": [HumanMessage(content="show gulab jamun")]
        }, runtime)

        self.assertIsNone(result["budget"])

        result = start_turn({
            "messages": [HumanMessage(content="something under 100")]
        }, runtime)

        self.assertEqual(result["max_item_price"], 100)
        self.assertIsNone(result["budget"])

        result = start_turn({
            "messages": [HumanMessage(content="make it two")],
            "explicit_cart_budget": 500
        }, runtime)

        self.assertEqual(result["budget"], 500)

        result = start_turn({
            "messages": [HumanMessage(content="any price")],
            "explicit_cart_budget": 500
        }, runtime)

        self.assertIsNone(result["budget"])


class AuthTests(unittest.TestCase):
    def test_old_confirmed_email_not_trusted(self):
        from app.services.auth_service import is_verified_user
        user=SimpleNamespace(email="test@example.net",email_confirmed_at="verified",app_metadata={})
        self.assertFalse(is_verified_user(user))
        user.app_metadata={"twiggy_verified_email":"test@example.net"}
        self.assertTrue(is_verified_user(user))
        user.email="another@example.net"
        self.assertFalse(is_verified_user(user))
        user.app_metadata={"twiggy_eval":True}
        self.assertTrue(is_verified_user(user))

    def test_auto_confirmed_signup_requires_otp(self):
        from app.routes.accounts import signup, Credentials
        c=Mock();c.auth.sign_up.return_value=SimpleNamespace(session=Mock())
        with patch("app.routes.accounts.get_auth_client",return_value=c),patch("app.routes.accounts.send_code") as send:
            result=signup(Credentials(email="person@example.net",password="safe-password"))
        self.assertTrue(result["requires_verification"])
        self.assertNotIn("token",result)
        send.assert_called_once_with("person@example.net","existing")

    def test_verify_code_marks_metadata_without_login(self):
        from app.routes.accounts import verify_email, EmailCode
        user=SimpleNamespace(id="uuid",email="person@example.net",email_confirmed_at="confirmed",app_metadata={})
        c=Mock();c.auth.verify_otp.return_value=SimpleNamespace(user=user,session=Mock())
        with patch("app.routes.accounts.get_auth_client",return_value=c),patch("app.routes.accounts.supabase") as admin:
            result=verify_email(EmailCode(email="person@example.net",token="123456"))
        self.assertTrue(result["verified"])
        self.assertNotIn("token",result)
        admin.auth.admin.update_user_by_id.assert_called_once_with("uuid",{"app_metadata":{"twiggy_verified_email":"person@example.net"}})
