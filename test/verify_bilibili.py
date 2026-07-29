import sys, os, json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kaname_pet.bilibili import BilibiliAPIClient as BilibiliClient

client = BilibiliClient(route="edge")
print("Edge 无头浏览器可用:", client.ready)

output = {"browser_ready": client.ready}

# 1. 走默认 Edge 无头浏览器方案（完整逻辑）
result = client.fetch_latest_dynamic()
print("\n[fetch_latest_dynamic] 结果:", result)
if result:
    did, text, link, live_on = result
    output["fetch_latest_dynamic"] = {
        "dynamic_id": did,
        "text": text,
        "link": link,
        "live_on": live_on,
    }
    print("  最新动态 id:", did)
    print("  文案:", text[:200])
    print("  链接:", link)
    print("  直播状态 live_on:", live_on)

# 2. 直接走 requests/WBI 接口，验证置顶/直播卡片是否被正确跳过
if client._session is not None:
    print("\n[requests/WBI 接口] 原始数据检查:")
    try:
        raw = client._do_fetch()
        code = raw.get("code")
        items = raw.get("data", {}).get("items", [])
        pinned = sum(1 for it in items if client._is_pinned(it))
        live_cards = sum(1 for it in items if client._is_live_card(it))
        live_on_items = client._extract_live_on_from_items(items)
        item, skipped_pinned, skipped_live = client._pick_latest_real_dynamic(items)
        output["requests_raw"] = {
            "code": code,
            "total_items": len(items),
            "pinned_count": pinned,
            "live_card_count": live_cards,
            "live_on_infer": live_on_items,
            "latest_real_id": item.get("id_str") if item else None,
            "skipped_pinned": skipped_pinned,
            "skipped_live": skipped_live,
        }
        print("  接口 code:", code)
        print("  原始 items 数量:", len(items))
        print("  其中置顶条目:", pinned)
        print("  其中直播卡片:", live_cards)
        print("  从 items 推断 live_on:", live_on_items)
        if item:
            print("  跳过置顶/直播卡片后最新动态 id:", item.get("id_str"))
            print("  跳过置顶数:", skipped_pinned, "跳过直播卡片数:", skipped_live)
        else:
            print("  跳过置顶/直播卡片后未找到真实动态")
    except Exception as e:
        output["requests_raw_error"] = str(e)
        print("  请求失败:", e)

with open("verify_bilibili_result.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)
