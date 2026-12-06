from fengge.claude_runner import MockClaudeRunner, parse_orders


def test_parse_orders_from_fence():
    text = """分析结束。

```json
{"orders":[{"symbol":"spy","side":"buy","qty":3,"limit_price":570,"reason":"宏观","asset_type":"stock"}]}
```
"""
    orders = parse_orders(text)
    assert len(orders) == 1
    assert orders[0].symbol == "SPY"
    assert orders[0].side == "BUY"


def test_mock_runner_emits_order():
    runner = MockClaudeRunner()
    result = runner.run("/overnight", "payload")
    assert result.orders
    assert result.orders[0].symbol == "AAPL"
