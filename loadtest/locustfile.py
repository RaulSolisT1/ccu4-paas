from locust import HttpUser, task, between, LoadTestShape


class User(HttpUser):
    wait_time = between(0.1, 0.5)

    @task(10)
    def work(self):
        self.client.get("/work")

    @task(1)
    def job(self):
        self.client.post("/job")


class BurstShape(LoadTestShape):
    # (hasta el segundo, usuarios, usuarios nuevos por segundo)
    stages = [(60, 10, 10), (420, 120, 20)]

    def tick(self):
        t = self.get_run_time()
        for end, users, rate in self.stages:
            if t < end:
                return (users, rate)
        return None
