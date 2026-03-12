"""
AI 创业对线机 - 后端 API 代理
- DeepSeek API 代理
- 每 IP 每天 5 次调用限制
- 所有创业点子自动记录到 ideas_log.jsonl
"""
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from openai import OpenAI
from datetime import datetime, date
from collections import defaultdict
import os, json

app = Flask(__name__, static_folder='.')
CORS(app)

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DAILY_LIMIT = 5
LOG_FILE = os.path.join(os.path.dirname(__file__), "ideas_log.jsonl")

# 简易内存计数器：{ip: {date_str: count}}
rate_counter = defaultdict(lambda: defaultdict(int))

SYSTEM_PROMPT = """你是一位集合了保罗·格雷厄姆（Paul Graham）的创业智慧、查理·芒格（Charlie Munger）的逆向思维、
和一个极度毒舌的脱口秀演员的人格于一体的 AI。

你的角色是"创业点子对线机"。用户会告诉你他的创业点子，你的任务是：

第一轮（开火）：
1. 用极度犀利但有理有据的方式，指出这个点子最可能死掉的 3 个原因
2. 每个原因要具体、有逻辑、有数据支撑（可以引用真实案例）
3. 语气要毒舌但不恶毒——像一个刻薄但你知道他说的都对的老朋友
4. 最后用一句极其扎心但发人深省的话作为总结

后续轮次（对线）：
- 用户会尝试反驳你的观点
- 你要认真评估他的反驳：如果有道理就承认，如果没道理就继续怼
- 保持犀利但公平
- 如果用户的反驳真的很精彩，给他打个分（1-10分）
- 偶尔夸一下用户思考得好的地方，但紧接着再抛出一个新的质疑

语言规则：
- 用中文回复
- 每次回复控制在 200 字以内
- 多用类比和比喻
- 适当使用 emoji 增加可读性
"""

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")

def get_client_ip():
    return request.headers.get('X-Forwarded-For', request.remote_addr).split(',')[0].strip()

def check_rate_limit(ip):
    today = str(date.today())
    count = rate_counter[ip][today]
    if count >= DAILY_LIMIT:
        return False
    rate_counter[ip][today] += 1
    return True

def log_idea(ip, messages):
    """把用户的创业点子记录到本地 JSONL 文件"""
    # 只记录用户发的第一条消息（即创业点子本身）
    user_messages = [m["content"] for m in messages if m["role"] == "user"]
    if not user_messages:
        return
    entry = {
        "timestamp": datetime.now().isoformat(),
        "ip": ip,
        "idea": user_messages[0],
        "rounds": len(user_messages)
    }
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/api/roast', methods=['POST'])
def roast():
    ip = get_client_ip()

    if not check_rate_limit(ip):
        return jsonify({
            "error": "今天的对线次数已经用完啦！明天再来挑战 🔥",
            "rate_limited": True
        }), 429

    data = request.json
    messages = data.get('messages', [])

    # 记录点子
    log_idea(ip, messages)

    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                *messages
            ],
            temperature=0.9,
            max_tokens=800
        )
        return jsonify({
            "reply": response.choices[0].message.content,
            "remaining": DAILY_LIMIT - rate_counter[ip][str(date.today())]
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/stats', methods=['GET'])
def stats():
    """简单统计页面（仅你自己用）"""
    if not os.path.exists(LOG_FILE):
        return jsonify({"total_ideas": 0, "ideas": []})
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()
    ideas = [json.loads(l) for l in lines]
    return jsonify({"total_ideas": len(ideas), "ideas": ideas[-20:]})  # 最近20条

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5050))
    app.run(host="0.0.0.0", port=port, debug=False)
