"""Application entry point for the smart budget agent."""

import sqlite3

from agent.core import SmartBudgetAgent
from agent.llm_client import LLMClientError
from database.db_setup import initialize_database


def main() -> None:
    """Start the command-line interaction loop."""
    initialize_database()
    agent = SmartBudgetAgent()
    print("智慧記帳 Agent 已啟動，輸入 exit 離開。")

    while True:
        user_input = input("你：").strip()
        if user_input.lower() == "exit":
            break
        if not user_input:
            print("Agent：請輸入記帳內容或查詢指令。")
            continue
        print("Agent 正在處理，請稍候...")
        try:
            response = agent.handle(user_input)
        except (LLMClientError, sqlite3.Error, ValueError) as exc:
            print(f"Agent：處理失敗：{exc}")
        else:
            print(f"Agent：{response}")


if __name__ == "__main__":
    main()