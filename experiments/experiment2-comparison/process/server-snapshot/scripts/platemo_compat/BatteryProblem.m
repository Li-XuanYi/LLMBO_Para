classdef BatteryProblem < handle
    properties
        N = 16;
        D = 6;
        M = 2;
        upper = ones(1,6);
        lower = zeros(1,6);
        encoding = ones(1,6);
        FE = 0;
        maxFE;
        initial;
        evalFcn;
        ledger = [];
        batchSizes = [];
    end
    methods
        function obj = BatteryProblem(initial, extra, evalFcn)
            obj.initial = initial;
            obj.maxFE = obj.N + extra;
            obj.evalFcn = evalFcn;
        end
        function result = Evaluation(obj, X)
            n = min(rows(X), obj.maxFE - obj.FE);
            if n <= 0
                error('PlatEMO:Termination', 'Budget used before next solver batch');
            end
            if obj.FE == 0
                assert(n == obj.N);
                X = obj.initial(:,1:6);
                Y = obj.initial(:,7:8);
            else
                X = min(max(X(1:n,:), obj.lower), obj.upper);
                assert(isreal(X) && all(isfinite(X(:))));
                Y = zeros(n, 2);
                for k = 1:n
                    Y(k,:) = obj.evalFcn(X(k,:), obj.FE + k - obj.N);
                end
            end
            assert(all(isfinite(Y(:))) && all(Y(:) >= 0));
            obj.FE = obj.FE + n;
            obj.batchSizes(end+1) = n;
            obj.ledger = [obj.ledger; X, Y];
            result = BatteryArchive(X, Y);
        end
    end
end
