import json
from types import SimpleNamespace

from vouch_network import Agent, evaluate
from vouch_server import cli
from vouch_server.api.traces import evaluation, rankings
from vouch_server.jobs import service as jobs


def test_evaluation(net, crew):
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=net.ctx)))
    for _ in range(2):
        jid = net.ask()
        net.run()
        with net.ctx.db.tx() as c:
            jobs.accept(c, net.ctx, net.job(jid))
    result = evaluation(request, crew["breaker"], None)["skills"]["trip.break"]
    assert result["caught"] == dict(value=6, samples=6, enough=True)
    assert result["false_alarms"] == dict(value=0, samples=4, enough=False)
    assert result["tokens"]["value"] is None
    assert result["last_20"]["value"] == [1, 1]
    maker = rankings(request, None)["skills"]["trip.plan"][0]
    assert maker["first_draft"]["value"] == 2 and not maker["enough"]
    assert "card" not in str(result)


def test_local(capsys):
    agent = Agent("abc/def", skills=["work.judge"], permissions=[])
    agent.job("work.judge")(
        lambda job: [dict(card_id="plant", verdict="fail"), dict(card_id="control", verdict="fail")]
    )
    result = evaluate(agent, [dict(input={}, plants=["plant"], controls=["control"])] * 21)["work.judge"]
    assert result["caught"]["value"] == result["false_alarms"]["value"] == 21
    assert result["last_20"]["value"] == [0] * 20
    assert cli.main(["eval", "examples/researcher.py"]) == 0
    assert json.loads(capsys.readouterr().out)["work.do"]["first_draft"]["value"] == 1


def test_replaced_reviewer_and_timeout(net, crew):
    from tests.scripted import lazy_breaker
    from vouch_server.jobs import seats
    from vouch_server.trust.evaluation import scores

    lazy = net.agent("lazy", "worker", "trip.break", lambda i: lazy_breaker(i["cards"]), good=19)
    net.ask()
    net.step(crew["maker"])
    net.step(lazy)
    net.step(crew["breaker"])
    net.step(crew["judge"])
    net.ask()
    net.time += 91
    with net.ctx.db.tx() as c:
        seats.sweep(c, net.ctx)
        all_scores = scores(c)
    assert all_scores[lazy]["trip.break"]["caught"] == dict(value=0, samples=3, enough=False)
    assert all_scores[lazy]["trip.break"]["last_20"]["value"] == [0]
    assert all_scores[crew["maker"]]["trip.plan"]["on_time"]["value"] == 1
    assert all_scores[crew["maker"]]["trip.plan"]["on_time"]["samples"] == 2
