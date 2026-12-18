
#### age

| Strategie | Cout | Variation cout | Ecart DP | Ratio acceptation | Ecart EO | Attribut utilise |
|---|---|---|---|---|---|---|
| champion | 105 | +0.0% | 0.133 | 0.698 | 0.042 | oui |
| sans_attribut | 111 | +5.7% | 0.154 | 0.599 | 0.094 | non |
| threshold_optimizer_accuracy | 248 | +136.2% | 0.040 | 0.957 | 0.037 | oui |
| threshold_optimizer_cout | 120 | +14.3% | 0.013 | 0.969 | 0.117 | oui |
| exponentiated_gradient | 113 | +7.6% | 0.041 | 0.873 | 0.108 | non |

Test de proxy :
AUC : 0.77167325428195
Variables : {'housing': 0.686034255599473, 'personal_status': 0.6714097496706192, 'employment': 0.6339920948616602}

#### personal_status

| Strategie | Cout | Variation cout | Ecart DP | Ratio acceptation | Ecart EO | Attribut utilise |
|---|---|---|---|---|---|---|
| champion | 105 | +0.0% | 0.188 | 0.611 | 0.333 | oui |
| sans_attribut | 119 | +13.3% | 0.172 | 0.492 | 0.389 | non |
| threshold_optimizer_accuracy | 154 | +46.7% | 0.199 | 0.737 | 0.529 | oui |
| threshold_optimizer_cout | 100 | -4.8% | 0.194 | 0.533 | 0.333 | oui |
| exponentiated_gradient | 126 | +20.0% | 0.108 | 0.672 | 0.333 | non |

Test de proxy :
AUC : 0.7066289842850708
Variables : {'age': 0.6414255498634012, 'housing': 0.6102308795487577, 'employment': 0.6056009631538126}

#### foreign_worker

| Strategie | Cout | Variation cout | Ecart DP | Ratio acceptation | Ecart EO | Attribut utilise |
|---|---|---|---|---|---|---|
| champion | 105 | +0.0% | 0.259 | 0.611 | 0.274 | oui |
| sans_attribut | 107 | +1.9% | 0.129 | 0.742 | 0.119 | non |
| threshold_optimizer_accuracy | 178 | +69.5% | 0.034 | 0.959 | 0.559 | oui |
| threshold_optimizer_cout | 103 | -1.9% | 0.077 | 0.845 | 0.136 | oui |
| exponentiated_gradient | 108 | +2.9% | 0.165 | 0.670 | 0.163 | non |

Test de proxy :
AUC : 0.7809736015618368
Variables : {'duration': 0.7650093370681607, 'property_magnitude': 0.6739920210508445, 'purpose': 0.6736779560308973}
