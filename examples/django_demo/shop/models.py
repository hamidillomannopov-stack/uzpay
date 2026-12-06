from django.db import models


class Order(models.Model):
    STATUS = [("new", "New"), ("paid", "Paid"), ("cancelled", "Cancelled")]

    title = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS, default="new")
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"#{self.pk} {self.title} — {self.amount} so'm ({self.status})"
