classdef ALGORITHM < handle
    % Octave adapter for the two upstream algorithms' loop lifecycle.
    properties
        batches = [];
    end
    methods
        function Solve(obj, problem)
            try
                obj.main(problem);
            catch err
                if ~strcmp(err.identifier, 'PlatEMO:Termination')
                    rethrow(err);
                end
            end
        end
    end
    methods (Access = protected)
        function keepGoing = NotTerminated(obj, problemArchive)
            global battery_problem
            count = length(problemArchive);
            assert(count == battery_problem.FE, 'Archive and ledger disagree');
            if ~isempty(obj.batches) && count == obj.batches(end)
                error('Battery:NoProgress', 'No evaluated candidates in the last iteration');
            end
            obj.batches(end+1) = count;
            keepGoing = battery_problem.FE < battery_problem.maxFE;
            if ~keepGoing
                error('PlatEMO:Termination', 'Budget used');
            end
        end
        function varargout = ParameterSet(~, varargin)
            varargout = varargin;
        end
    end
end
