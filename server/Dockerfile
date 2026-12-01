FROM python:3.12-slim
WORKDIR /app
COPY engine.py mt5_snapshot.py rules_v2.py feed.py sessions.py quote_model.py subscriptions.py ea_store.py demo_journal.py global_risk.py demo_status.py .
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENV QUANT_BIND=0.0.0.0 QUANT_STATE=/data/state.json PYTHONDONTWRITEBYTECODE=1
EXPOSE 8765
CMD ["python","-u","engine.py"]
