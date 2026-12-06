from django.db import models


class PaymentTransaction(models.Model):
    STATE_CHOICES = [
        (1, "Created"),
        (2, "Paid"),
        (-1, "Cancelled"),
        (-2, "Cancelled after payment"),
    ]

    provider = models.CharField(max_length=10)
    external_id = models.CharField(max_length=64)
    order_id = models.CharField(max_length=64)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    state = models.SmallIntegerField(choices=STATE_CHOICES, default=1)
    create_time = models.BigIntegerField(default=0)
    perform_time = models.BigIntegerField(default=0)
    cancel_time = models.BigIntegerField(default=0)
    reason = models.SmallIntegerField(null=True, blank=True)
    extra = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "external_id"], name="uzpay_provider_external_id"),
        ]
        indexes = [
            models.Index(fields=["provider", "order_id", "state"], name="uzpay_order_state"),
            models.Index(fields=["provider", "create_time"], name="uzpay_create_time"),
        ]
        ordering = ["-create_time"]

    def __str__(self):
        return f"{self.provider} {self.external_id} -> {self.order_id} ({self.get_state_display()})"
